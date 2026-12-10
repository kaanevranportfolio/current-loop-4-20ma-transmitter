% SKILL_VERSION = "3.0.0"
function pl = port_library()
% port_library -- openEMS diferansiyel toplu port ve PML-denetimli iletim hatti port kutuphanesi.
%
% Kullanim:
%   pl = port_library();
%   [CSX, p_pos, p_neg] = pl.add_diff_lumped_ports(CSX, mesh, 999, 1, 2, 45, pa_pos, pb_pos, pa_neg, pb_neg, [0 0 1], true);

  pl.add_diff_lumped_ports = @add_diff_lumped_ports_fn;
  pl.add_tl_port_checked   = @add_tl_port_checked_fn;
end

function [CSX, p_pos, p_neg] = add_diff_lumped_ports_fn(CSX, mesh, prio, idx_pos, idx_neg, R_single, pa_pos, pb_pos, pa_neg, pb_neg, dir_vec, excite)
% add_diff_lumped_ports -- Sert mesh cizgisi kontroluyle diferansiyel toplu port cifti ekler (zit polarite).
  if nargin < 12, excite = false; end
  tol = 1e-6;
  for k = 1:3
    if abs(dir_vec(k)) == 0
      % Port duzlemi eksenlerinden sabit olanlar sert mesh cizgisinde olmali
      vals = [pa_pos(k), pb_pos(k), pa_neg(k), pb_neg(k)];
      grid = get_axis(mesh, k);
      for v = vals
        if min(abs(grid - v)) > tol
          error('port_library:add_diff_lumped_ports', ...
            'Port koordinati (eksen=%d, val=%.6g) sert mesh cizgisi uzerinde degil!', k, v);
        end
      end
    end
  end

  [CSX, p_pos] = AddLumpedPort(CSX, prio, idx_pos, R_single, pa_pos, pb_pos, dir_vec, excite);
  % Negatif bacak zit yonde uyarilir (pb_neg -> pa_neg)
  [CSX, p_neg] = AddLumpedPort(CSX, prio, idx_neg, R_single, pb_neg, pa_neg, dir_vec, excite);
end

function [CSX, port] = add_tl_port_checked_fn(CSX, mesh, kind, prio, idx, name, start_pt, stop_pt, dir_prop, dir_e, varargin)
% add_tl_port_checked -- AddMSLPort veya AddCPWPort cagrisini PML giris siniri kontroluyle sarar.
  axis_idx = find(abs(dir_prop) > 0, 1);
  if isempty(axis_idx)
    error('port_library:add_tl_port_checked', 'Gecersiz yayilim yonu vektoru.');
  end
  grid = get_axis(mesh, axis_idx);
  tol = 1e-6;
  touches_outer = (min(abs([start_pt(axis_idx), stop_pt(axis_idx)] - grid(1))) < tol) || ...
                  (min(abs([start_pt(axis_idx), stop_pt(axis_idx)] - grid(end))) < tol);
  if ~touches_outer
    error('port_library:add_tl_port_checked', ...
      'TL port (idx=%d) PML dis sinirina (%.4g veya %.4g) temas etmiyor! Enerji tuzagi riski.', idx, grid(1), grid(end));
  end

  if strcmpi(kind, 'MSL')
    [CSX, port] = AddMSLPort(CSX, prio, idx, name, start_pt, stop_pt, dir_prop, dir_e, varargin{:});
  elseif strcmpi(kind, 'CPW')
    [CSX, port] = AddCPWPort(CSX, prio, idx, name, start_pt, stop_pt, dir_prop, dir_e, varargin{:});
  else
    error('port_library:add_tl_port_checked', 'Bilinmeyen TL port turu: %s', kind);
  end
end

function g = get_axis(mesh, k)
  if k == 1, g = mesh.x;
  elseif k == 2, g = mesh.y;
  else, g = mesh.z;
  end
end
