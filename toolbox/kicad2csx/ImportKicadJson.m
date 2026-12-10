% SKILL_VERSION = "3.0.0"
function [CSX, kc] = ImportKicadJson(CSX, file, varargin)
% [CSX, kc] = ImportKicadJson(CSX, file, ...)  -- T-009: kicad2csx.py JSON'undan CSXCAD geometrisi kurar.
%
% Cizim birimi mm (DefineRectGrid(CSX, 1e-3, mesh) ile kullan). Koordinat: X = x_kicad, Y = -y_kicad,
% z yukari, z = 0 en alt bakir; bakir kalinligi z yiginina katilmaz (bkz. toolbox\kicad2csx\README.md).
%
% Secenekler (ad, deger):
%   'copper'  : 'pec' (varsayilan; AddMetal, sifir kalinlik AddPolygon) | 'sheet' (AddConductingSheet, sigma, t)
%               | 'thick' (AddMetal + AddLinPoly kalinlik t; ust katman yukari, alt katman asagi uzar)
%   'sigma'   : 5.8e7 S/m ('sheet' icin)
%   'unit'    : cizim biriminin metre karsiligi, 1e-3 ('sheet' kalinligi icin)
%   'mask'    : false (varsayilan) | true -> maske katmanlarini dielektrik olarak ekle
%   'loss'    : false (varsayilan, kayipsiz) | true -> kappa = 2*pi*f_kappa*eps0*er*tand
%   'f_kappa' : 1e9 Hz
%   'vias'    : true -> via/PTH namlusu PEC silindir (yaricap r_drill), z0..z1
%   'outline' : true -> dielektrik kart dis sinirinin (en buyuk Edge.Cuts dongusu) LinPoly'si;
%               false ya da dongu yoksa bbox kutusu
% Oncelikler: maske 90, dielektrik 100, bakir 200, via 300.
%
% Cikti kc: .d (ham JSON), .layers (name, z, t, side, prop), .diel (name, z0, z1, er, tand, prop, kind),
%           .bbox [xmin xmax ymin ymax], .outline (hucre: Nx2), .polygons (struct: layer, net, kind, src, pts Nx2),
%           .nvia, .prop_via
o = struct('copper','pec', 'sigma',5.8e7, 'unit',1e-3, 'mask',false, 'loss',false, 'f_kappa',1e9, 'vias',true, 'outline',true);
for k = 1:2:numel(varargin), o.(varargin{k}) = varargin{k+1}; end
EPS0 = 8.854187817e-12;

d = jsondecode(fileread(file));
st = d.stackup; if ~iscell(st), st = num2cell(st); end
pg = d.polygons; if iscell(pg), pg = [pg{:}]; end   % kicad2csx tum cokgenlere ayni alanlari yazar
ol = d.outline;
if isnumeric(ol)                                   % jsondecode esit uzunluklu donguleri 3B diziye birlestirir
  if ndims(ol) == 3, ol = arrayfun(@(i) squeeze(ol(i,:,:)), 1:size(ol,1), 'UniformOutput', false);
  elseif isempty(ol), ol = {}; else, ol = {ol}; end
end
kc.d = d; kc.bbox = d.bbox(:)'; kc.outline = ol; kc.polygons = pg;
kc.layers = struct('name',{},'z',{},'t',{},'side',{},'prop',{});
kc.diel = struct('name',{},'z0',{},'z1',{},'er',{},'tand',{},'prop',{},'kind',{});

% --- dielektrikler (ve istenirse maske)
for k = 1:numel(st)
  s = st{k};
  if strcmp(s.kind,'copper')
    kc.layers(end+1) = struct('name',s.name,'z',s.z,'t',s.t,'side',s.side,'prop',[s.name '_copper']);
    continue
  end
  if strcmp(s.kind,'mask') && ~o.mask, continue; end
  if ~isfield(s,'z0'), continue; end
  prop = ['Dielectric_' strrep(s.name,' ','_')];
  args = {'Epsilon', s.er};
  if o.loss && s.tand > 0, args = [args {'Kappa', 2*pi*o.f_kappa*EPS0*s.er*s.tand}]; end
  CSX = AddMaterial(CSX, prop);  CSX = SetMaterialProperty(CSX, prop, args{:});
  prio = 100; if strcmp(s.kind,'mask'), prio = 90; end
  if o.outline && ~isempty(ol)
    P = ol{1}; if numel(ol) > 1, warning('ImportKicadJson: %d Edge.Cuts dongusu; yalniz en buyugu (dis sinir), delikler yok', numel(ol)); end
    CSX = AddLinPoly(CSX, prop, prio, 2, s.z0, P', s.z1 - s.z0);
  else
    b = kc.bbox; CSX = AddBox(CSX, prop, prio, [b(1) b(3) s.z0], [b(2) b(4) s.z1]);
  end
  kc.diel(end+1) = struct('name',s.name,'z0',s.z0,'z1',s.z1,'er',s.er,'tand',s.tand,'prop',prop,'kind',s.kind);
end

% --- bakir ozellikleri (katman basina bir ozellik)
for k = 1:numel(kc.layers)
  L = kc.layers(k);
  switch lower(o.copper)
    case {'pec','thick'}, CSX = AddMetal(CSX, L.prop);
    case 'sheet',         CSX = AddConductingSheet(CSX, L.prop, o.sigma, L.t*o.unit);
    otherwise, error('copper: pec | sheet | thick');
  end
end
lnames = {kc.layers.name};
for k = 1:numel(pg)
  p = pg(k); i = find(strcmp(lnames, p.layer), 1);
  if isempty(i), continue; end
  L = kc.layers(i); P = p.pts';
  if strcmpi(o.copper,'thick')
    switch L.side
      case 'top',    CSX = AddLinPoly(CSX, L.prop, 200, 2, L.z, P, L.t);
      case 'bottom', CSX = AddLinPoly(CSX, L.prop, 200, 2, L.z - L.t, P, L.t);
      otherwise,     CSX = AddLinPoly(CSX, L.prop, 200, 2, L.z - L.t/2, P, L.t);
    end
  else
    CSX = AddPolygon(CSX, L.prop, 200, 2, L.z, P);
  end
end

% --- via / PTH namlulari
kc.nvia = 0; kc.prop_via = 'via_barrel';
v = d.vias; if ~iscell(v), v = num2cell(v); end   % alanlari farkli olabilir: hucre hucre
if o.vias && ~isempty(v)
  CSX = AddMetal(CSX, kc.prop_via);
  for k = 1:numel(v)
    q = v{k};
    if q.z1 > q.z0 && q.r_drill > 0
      CSX = AddCylinder(CSX, kc.prop_via, 300, [q.x q.y q.z0], [q.x q.y q.z1], q.r_drill);
      kc.nvia = kc.nvia + 1;
    end
  end
end
fprintf('ImportKicadJson: %s | %d bakir katman, %d dielektrik, %d cokgen, %d silindir | bakir %s\n', ...
  file, numel(kc.layers), numel(kc.diel), numel(pg), kc.nvia, o.copper);
end
