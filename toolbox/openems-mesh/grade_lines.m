% SKILL_VERSION = "3.0.0"
function x = grade_lines(fx, mr, q)
% x = grade_lines(fx, mr, q) -- T-010 mesh kademelendirici (SmoothMeshLines yerine).
% fx: sabit cizgiler (hepsi korunur), mr: en buyuk hucre, q: hedef komsu oran (1.3).
% Her sabit cizgide yerel hucre d = min(komsu bosluklar, mr). Her aralik [a,b] icinde
% hucre profili s_k = min(da*q^k, db*q^(n-1-k), mr); n, sum(s)/L oranini 1'e en yakin
% yapan sayi; profil araliga tam sigacak sekilde olceklenir (oran q'yu biraz asabilir,
% cikti betikte olculur ve log'a yazilir).
fx = unique(fx(:)');  g = diff(fx);
if numel(fx) < 2, x = fx; return; end
d = min([g(1), min(g(1:end-1), g(2:end)), g(end)], mr);
x = fx(1);
for i = 1:numel(g)
  L = g(i);  da = d(i);  db = d(i+1);
  best = []; berr = inf;
  for n = 1:ceil(L/min(da,db))+1
    k = 0:n-1;
    s = min([da*q.^k; db*q.^(n-1-k); mr*ones(1,n)]);
    e = abs(log(L/sum(s)));
    if e < berr, berr = e; best = s; end
    if sum(s) > 1.5*L, break; end
  end
  s = best*L/sum(best);
  seg = fx(i) + cumsum(s);
  seg(end) = fx(i+1);   % IEEE-754 kayan nokta kaymasini (orn. 3.55e-15) onle
  x = [x, seg];
end
x(end) = fx(end);
x = unique(x);
end
