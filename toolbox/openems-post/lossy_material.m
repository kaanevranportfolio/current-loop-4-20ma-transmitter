% SKILL_VERSION = "3.0.0"
function lm = lossy_material()
% lossy_material -- openEMS kayipli metal (ConductingSheet + Hammerstad) ve kayipli dielektrik kutuphanesi.
%
% Kullanim:
%   lm = lossy_material();
%   [CSX, sigma_eff] = lm.add_conducting_sheet(CSX, 'F_Cu', 5.8e7, 35e-6, 1.0e-6, 2.0e9);
%   CSX = lm.add_lossy_dielectric(CSX, 'FR4', 4.5, 0.02, 1.0e9);

  lm.add_conducting_sheet = @add_conducting_sheet_fn;
  lm.add_lossy_dielectric = @add_lossy_dielectric_fn;
end

function [CSX, sigma_eff] = add_conducting_sheet_fn(CSX, name, sigma, thickness, rms_roughness, f_ref)
% add_conducting_sheet -- Bakir/metal tabakasi ekler; opsiyonel Hammerstad-Jensen puruzluluk duzeltmesi uygular.
  if nargin < 3 || isempty(sigma), sigma = 5.8e7; end
  if nargin < 4 || isempty(thickness), thickness = 35e-6; end
  if nargin < 5 || isempty(rms_roughness), rms_roughness = 0; end
  if nargin < 6 || isempty(f_ref), f_ref = 1.0e9; end

  sigma_eff = sigma;
  if rms_roughness > 0 && f_ref > 0 && sigma > 0
    mu0 = 4 * pi * 1e-7;
    delta = 1.0 / sqrt(pi * f_ref * mu0 * sigma);
    k_rough = 1.0 + (2.0 / pi) * atan(1.4 * (rms_roughness / delta)^2);
    % Yuzey direnci k_rough carpanina ciktigi icin etkin iletkenlik 1/k_rough^2 oraninda azalir
    sigma_eff = sigma / (k_rough^2);
  end
  CSX = AddConductingSheet(CSX, name, sigma_eff, thickness);
end

function [CSX, kappa] = add_lossy_dielectric_fn(CSX, name, eps_r, tan_d, f_ref)
% add_lossy_dielectric -- Sabit tan_d'den f_ref frekansinda esdeger iletkenlik kappa ile dielektrik ekler.
  if nargin < 4 || isempty(tan_d), tan_d = 0; end
  if nargin < 5 || isempty(f_ref), f_ref = 1.0e9; end

  eps0 = 8.854187817e-12;
  kappa = 2 * pi * f_ref * eps0 * eps_r * tan_d;
  CSX = AddMaterial(CSX, name);
  if kappa > 0
    CSX = SetMaterialProperty(CSX, name, 'Epsilon', eps_r, 'Kappa', kappa);
  else
    CSX = SetMaterialProperty(CSX, name, 'Epsilon', eps_r);
  end
end
