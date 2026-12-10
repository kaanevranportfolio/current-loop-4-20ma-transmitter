% SKILL_VERSION = "3.0.0"
function [FDTD, fs, T0, tau] = set_sgauss_excite(FDTD, f_min, f_max)
% [FDTD, fs, T0, tau] = set_sgauss_excite(FDTD, f_min, f_max)
% DC bileseni tam sifir Gauss x sin uyarimi (SetCustomExcite).
% T0 = 9/(2*pi*fc), tau = 3/(2*pi*fc), fc = (f_max - f_min)/2, f0 = (f_min + f_max)/2.
f0 = (f_min + f_max)/2;
fc = (f_max - f_min)/2;
T0 = 9/(2*pi*fc);
tau = 3/(2*pi*fc);
fs = sprintf('sin(2*pi*%.6g*(t-%.6g))*exp(-((t-%.6g)/%.6g)^2)', f0, T0, T0, tau);
FDTD = SetCustomExcite(FDTD, f_max, fs);
end
