% SKILL_VERSION = "3.0.0"
function [CSX, fd] = fd_add_dumps(CSX, mesh, ztop, geom, jfile, os)
% [CSX, fd] = fd_add_dumps(CSX, mesh, ztop, geom, jfile, os) -- T-023: ParaView icin zaman alani E dokumu (VTK .vtr).
% Iki duzlem, PML disinda (mesh.x(9)..mesh.x(end-8), mesh.y(9)..mesh.y(end-8)):
%   Et_xy : z = bakirin hemen ustundeki ilk mesh cizgisi (z > ztop), x-y duzlemi (dalga hat boyunca)
%   Et_yz : x = 1.5 mm'ye en yakin mesh cizgisi (cit via'lari x = 0, 3, ... arasinda), y-z kesiti, z 0..6 mm
% DumpType 0 (E, zaman alani), FileType 0 (VTK), DumpMode 1 (dugum enterpolasyonu, AddDump varsayilani).
% os: dokum kutusunun kendi OverSampling'i (yalniz bu dokumler; prob/port ornekleri InitFDTD varsayilaninda kalir).
% geom: struct (traces, gnd, slab, vias, pml, h, title; mm) -> jfile (ParaView betigi okur).
zq = mesh.z(find(mesh.z > ztop + 1e-9, 1));
[~, ix] = min(abs(mesh.x - 1.5));  xq = mesh.x(ix);
x0 = mesh.x(9); x1 = mesh.x(end-8); y0 = mesh.y(9); y1 = mesh.y(end-8);
CSX = AddDump(CSX, 'Et_xy', 'DumpType', 0, 'FileType', 0, 'DumpMode', 1, 'OverSampling', os);
CSX = AddBox(CSX, 'Et_xy', 0, [x0 y0 zq], [x1 y1 zq]);
CSX = AddDump(CSX, 'Et_yz', 'DumpType', 0, 'FileType', 0, 'DumpMode', 1, 'OverSampling', os);
CSX = AddBox(CSX, 'Et_yz', 0, [xq y0 0], [xq y1 6]);
fd = struct('z_xy', zq, 'x_yz', xq, 'box', [x0 x1 y0 y1], 'oversampling', os);
geom.dump = fd;
fid = fopen(jfile, 'w'); fprintf(fid, '%s\n', jsonencode(geom)); fclose(fid);
fprintf('Alan dokumu (T-023): Et_xy z = %.4f mm, Et_yz x = %.4f mm, kutu x %.2f..%.2f y %.2f..%.2f (PML disi), VTK, DumpMode 1, OverSampling %d | geometri %s\n', ...
  zq, xq, x0, x1, y0, y1, os, jfile);
end
