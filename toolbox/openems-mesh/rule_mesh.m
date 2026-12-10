% SKILL_VERSION = "3.0.0"
function [mesh, stats] = rule_mesh(cfg)
% [mesh, stats] = rule_mesh(cfg) -- Kural tabanli 3B FDTD mesh uretici.
%
% 1/3-2/3 metal kenar kurali, sert port/duzlem kilidi (lock_*), dalga boyu
% ust hucre siniri (lambda_min / ppw) ve grade_lines tabanli kademelendirme
% uygular. Olcekleme kaynakli ppw veya komsu oran asimlarini otomatik
% ara-capa (anchor) ve mr_try ayariyla duzeltir.
%
% cfg alanlari (eksikler varsayilan alir):
%   unit      : metre cinsinden uzunluk birimi (varsayilan 1e-3 -> mm)
%   f_max     : en yuksek frekans [Hz] (varsayilan 2e9)
%   eps_r_max : en yuksek bagil dielektrik sabiti (varsayilan 4.4)
%   ppw       : en kucuk dalga boyu basina en az hucre (varsayilan 20)
%   q         : hedef komsu hucre orani (varsayilan 1.3)
%   edge_res  : metal kenari 1/3-2/3 hucre boyu [unit] (varsayilan mr_disp/3)
%   mr_x, mr_y, mr_z : kullanici ust hucre siniri [unit] (lambda_min/ppw ile sinirlanir)
%   metal_x, metal_y : Nx2 [a, b] metal kenar araliklari [unit]
%   lock_x, lock_y, lock_z : sert kilitli duzlemler (port, 2B sheet, arayuz)
%   bounds_x, bounds_y, bounds_z : [min, max] hacim sinirlari [unit]
%   z_layers  : katman sinir koordinatlari [z0, z1, ...] [unit]
%   z_cells   : katmanlar arasi en az hucre sayisi (skaler veya vektor)

  if nargin < 1 || isempty(cfg)
    cfg = struct();
  end

  c0 = 299792458;
  unit      = get_opt(cfg, 'unit', 1e-3);
  f_max     = get_opt(cfg, 'f_max', 2e9);
  eps_r_max = get_opt(cfg, 'eps_r_max', 4.4);
  ppw       = get_opt(cfg, 'ppw', 20);
  q         = get_opt(cfg, 'q', 1.3);

  lambda_min_u = (c0 / (f_max * sqrt(eps_r_max))) / unit;
  mr_disp = lambda_min_u / ppw;

  edge_res = get_opt(cfg, 'edge_res', mr_disp / 3);
  mr_x = min(get_opt(cfg, 'mr_x', mr_disp), mr_disp);
  mr_y = min(get_opt(cfg, 'mr_y', mr_disp), mr_disp);
  mr_z = min(get_opt(cfg, 'mr_z', mr_disp), mr_disp);

  metal_x  = get_opt(cfg, 'metal_x', []);
  metal_y  = get_opt(cfg, 'metal_y', []);
  lock_x   = get_opt(cfg, 'lock_x', []);
  lock_y   = get_opt(cfg, 'lock_y', []);
  lock_z   = get_opt(cfg, 'lock_z', []);
  bounds_x = get_opt(cfg, 'bounds_x', []);
  bounds_y = get_opt(cfg, 'bounds_y', []);
  bounds_z = get_opt(cfg, 'bounds_z', []);
  z_layers = get_opt(cfg, 'z_layers', []);
  z_cells  = get_opt(cfg, 'z_cells', []);

  if ~isempty(z_layers)
    zl = unique(z_layers(:)');
    lock_z = [lock_z(:)', zl];
  else
    zl = [];
  end

  [mesh.x, locks_ok_x] = build_axis(metal_x, lock_x, bounds_x, [], [], mr_x, q, edge_res);
  [mesh.y, locks_ok_y] = build_axis(metal_y, lock_y, bounds_y, [], [], mr_y, q, edge_res);
  [mesh.z, locks_ok_z] = build_axis([],      lock_z, bounds_z, zl, z_cells, mr_z, q, edge_res);

  stats = compute_stats(mesh, unit, lambda_min_u, c0, locks_ok_x && locks_ok_y && locks_ok_z);
end

function val = get_opt(s, name, default_val)
  if isfield(s, name) && ~isempty(s.(name))
    val = s.(name);
  else
    val = default_val;
  end
end

function [lines, locks_ok] = build_axis(metals, locks, bounds, z_layers, z_cells, mr, q, edge_res)
  locks = unique(locks(:)');
  hard = locks;
  if ~isempty(bounds)
    b_lo = min(bounds);
    b_hi = max(bounds);
    hard = unique([hard, b_lo, b_hi]);
  else
    b_lo = -inf;
    b_hi = inf;
  end

  edge_pts = [];
  if ~isempty(metals)
    if size(metals, 2) ~= 2
      error('rule_mesh: metal araliklari Nx2 matris olmalidir.');
    end
    for i = 1:size(metals, 1)
      a = metals(i, 1);
      b = metals(i, 2);
      if ~(isfinite(a) && isfinite(b)) || (b <= a)
        continue;
      end
      d_e = min(edge_res, (b - a) / 3);
      pts = [a - (2/3) * d_e, a + (1/3) * d_e, b - (1/3) * d_e, b + (2/3) * d_e];
      edge_pts = [edge_pts, pts]; %#ok<AGROW>
    end
  end

  soft = edge_pts;
  if isfinite(b_lo) && isfinite(b_hi)
    soft = soft(soft > b_lo + 1e-12 & soft < b_hi - 1e-12);
  end

  % Sert noktalara 1e-9 yakinliktaki yumusak noktalari temizle (kilit kaymasini onle)
  clean_soft = [];
  for j = 1:numel(soft)
    p = soft(j);
    if ~isempty(hard) && any(abs(hard - p) < 1e-9)
      continue;
    end
    if ~isempty(clean_soft) && any(abs(clean_soft - p) < 1e-9)
      continue;
    end
    clean_soft = [clean_soft, p]; %#ok<AGROW>
  end

  fx = unique([hard, clean_soft]);
  if numel(fx) < 2
    lines = fx;
    locks_ok = check_locks(lines, locks);
    return;
  end

  ratio_lim = max(q * 1.15, 1.50);
  mr_try = mr;
  lines = grade_lines(fx, mr_try, q);

  % 1) Katman hucre sayisi ve komsu oran sicramalarini yumusat
  for iter = 1:12
    added = false;

    % Katman ici min hucre sayisi (z_layers / z_cells)
    if ~isempty(z_layers) && ~isempty(z_cells) && numel(z_layers) >= 2
      for k = 1:(numel(z_layers) - 1)
        if isscalar(z_cells)
          nc = z_cells;
        else
          nc = z_cells(min(k, numel(z_cells)));
        end
        za = z_layers(k);
        zb = z_layers(k + 1);
        in_layer = lines(lines >= za - 1e-12 & lines <= zb + 1e-12);
        n_have = max(0, numel(in_layer) - 1);
        if n_have < nc && n_have >= 1
          d_lay = diff(in_layer);
          [~, idx_max] = max(d_lay);
          mid_pt = 0.5 * (in_layer(idx_max) + in_layer(idx_max + 1));
          if ~any(abs(fx - mid_pt) < 1e-9)
            fx = unique([fx, mid_pt]);
            added = true;
          end
        end
      end
    end

    % Sabit cizgi gecislerinde oran > ratio_lim ise buyuk hucreye gecis capasi ekle
    d = diff(lines);
    if numel(d) >= 2
      r_l = d(2:end) ./ d(1:end-1);
      r_r = d(1:end-1) ./ d(2:end);
      [rmax_l, il] = max(r_l);
      [rmax_r, ir] = max(r_r);
      if max(rmax_l, rmax_r) > ratio_lim
        if rmax_l >= rmax_r
          k = il;
          step = min(d(k) * q, 0.5 * d(k + 1));
          anchor = lines(k + 1) + step;
        else
          k = ir;
          step = min(d(k + 1) * q, 0.5 * d(k));
          anchor = lines(k + 1) - step;
        end
        if anchor > fx(1) + 1e-9 && anchor < fx(end) - 1e-9 && ~any(abs(fx - anchor) < 1e-9)
          fx = unique([fx, anchor]);
          added = true;
        end
      end
    end

    if ~added
      break;
    end
    lines = grade_lines(fx, mr_try, q);
  end

  % 2) Olcekleme nedeniyle max_cell > mr olduysa mr_try'i kademeli dusur
  for iter = 1:6
    if max(diff(lines)) <= mr * (1 + 1e-6)
      break;
    end
    mr_try = mr_try * min(0.95, mr / max(diff(lines)));
    lines = grade_lines(fx, mr_try, q);
  end

  locks_ok = check_locks(lines, locks);
end

function ok = check_locks(lines, locks)
  ok = true;
  for k = 1:numel(locks)
    if isempty(lines) || min(abs(lines - locks(k))) > 1e-12
      ok = false;
      break;
    end
  end
end

function stats = compute_stats(mesh, unit, lambda_min_u, c0, locks_ok)
  [nx, min_dx, max_dx, rat_x] = axis_metrics(mesh.x);
  [ny, min_dy, max_dy, rat_y] = axis_metrics(mesh.y);
  [nz, min_dz, max_dz, rat_z] = axis_metrics(mesh.z);

  stats.Nx = nx;
  stats.Ny = ny;
  stats.Nz = nz;
  stats.N_total = nx * ny * nz;
  stats.min_dx = min_dx;
  stats.max_dx = max_dx;
  stats.max_ratio_x = rat_x;
  stats.min_dy = min_dy;
  stats.max_dy = max_dy;
  stats.max_ratio_y = rat_y;
  stats.min_dz = min_dz;
  stats.max_dz = max_dz;
  stats.max_ratio_z = rat_z;
  stats.lambda_min_u = lambda_min_u;

  max_cell = max([max_dx, max_dy, max_dz]);
  if max_cell > 0
    stats.ppw_eff = lambda_min_u / max_cell;
  else
    stats.ppw_eff = inf;
  end

  inv_sq = 0;
  if min_dx > 0, inv_sq = inv_sq + 1 / (min_dx * unit)^2; end
  if min_dy > 0, inv_sq = inv_sq + 1 / (min_dy * unit)^2; end
  if min_dz > 0, inv_sq = inv_sq + 1 / (min_dz * unit)^2; end
  if inv_sq > 0
    stats.dt_cfl_s = 1 / (c0 * sqrt(inv_sq));
  else
    stats.dt_cfl_s = inf;
  end
  stats.locks_ok = locks_ok;
end

function [n_cells, dmin, dmax, max_rat] = axis_metrics(lines)
  if numel(lines) < 2
    n_cells = 0; dmin = 0; dmax = 0; max_rat = 1.0;
    return;
  end
  d = diff(lines);
  n_cells = numel(d);
  dmin = min(d);
  dmax = max(d);
  if numel(d) < 2
    max_rat = 1.0;
  else
    r = max(d(2:end) ./ d(1:end-1), d(1:end-1) ./ d(2:end));
    max_rat = max(r);
  end
end
