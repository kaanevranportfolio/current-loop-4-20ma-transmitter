%% test_phase3_octave.m -- Faz 3 Octave kutuphaneleri (lossy_material, port_library) birim testi (run_sim=0).
% SKILL_VERSION = "3.0.0"
close all; clc;
if ~exist('InitFDTD', 'file'), addpath('C:\openEMS\matlab'); end
this_dir = fileparts(mfilename('fullpath'));
addpath(this_dir);

lm = lossy_material();
pl = port_library();

FDTD = InitFDTD('NrTS', 1000, 'EndCriteria', 1e-5);
FDTD = SetGaussExcite(FDTD, 1.5e9, 1.5e9);
FDTD = SetBoundaryCond(FDTD, {'PML_8','PML_8','MUR','MUR','PEC','MUR'});

mesh.x = [-10, -5, 0, 5, 10];
mesh.y = [-5, -1, -0.5, 0.5, 1, 5];
mesh.z = [0, 0.5, 1.5, 5];
mesh = AddPML(mesh, 8);

CSX = InitCSX();
CSX = DefineRectGrid(CSX, 1e-3, mesh);

[CSX, sigma_eff] = lm.add_conducting_sheet(CSX, 'CopperSheet', 5.8e7, 35e-6, 1.0e-6, 2.0e9);
assert(sigma_eff < 5.8e7 && sigma_eff > 1e7, 'Hammerstad sigma_eff aralik disi!');
CSX = AddBox(CSX, 'CopperSheet', 10, [-5 -0.5 1.5], [5 0.5 1.5]);

[CSX, kappa] = lm.add_lossy_dielectric(CSX, 'FR4_Lossy', 4.5, 0.02, 1.0e9);
assert(kappa > 0, 'FR4 kappa pozitif olmali!');
CSX = AddBox(CSX, 'FR4_Lossy', 1, [-10 -5 0], [10 5 1.5]);

[CSX, p1, p2] = pl.add_diff_lumped_ports(CSX, mesh, 999, 1, 2, 45, [-5 -1 0], [-5 -0.5 1.5], [-5 0.5 0], [-5 1 1.5], [0 0 1], true);
assert(isstruct(p1) && isstruct(p2), 'Diferansiyel port yapisi gecersiz!');

tmp_xml = fullfile(tempdir, 'test_phase3_openems.xml');
WriteOpenEMS(tmp_xml, FDTD, CSX);
assert(exist(tmp_xml, 'file') == 2, 'XML yazilamadi!');
delete(tmp_xml);

fprintf('test_phase3_octave.m BASARILI | sigma_eff=%.3e S/m | kappa=%.4e S/m\n', sigma_eff, kappa);
