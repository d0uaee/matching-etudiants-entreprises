/* ==========================================================================
   Comportement du layout (sidebar). Aucun appel au serveur.
   - Ordinateur : le bouton « Réduire le menu » replie la sidebar en icônes ;
     le choix est gardé dans le navigateur (localStorage).
   - Tablette / mobile : la sidebar est un tiroir qu'on ouvre avec le bouton
     menu de la barre du haut, et qu'on ferme avec le fond grisé ou Échap.
   ========================================================================== */
(function () {
  var root = document.documentElement;
  var sidebar = document.getElementById('sidebar');
  if (!sidebar) return;                       // visiteur : pas de sidebar

  function setCollapsed(collapsed) {
    root.classList.toggle('sb-collapsed', collapsed);
    try { localStorage.setItem('sidebar', collapsed ? 'collapsed' : 'expanded'); } catch (e) {}
    var btn = document.querySelector('[data-sidebar-collapse]');
    if (btn) {
      var label = collapsed ? 'Déplier le menu' : 'Réduire le menu';
      btn.setAttribute('aria-label', label);
      btn.setAttribute('title', label);
    }
  }

  function setOpen(open) {
    root.classList.toggle('sb-open', open);
    var opener = document.querySelector('[data-sidebar-open]');
    if (opener) opener.setAttribute('aria-expanded', open ? 'true' : 'false');
  }

  document.addEventListener('click', function (e) {
    if (e.target.closest('[data-sidebar-collapse]')) {
      setCollapsed(!root.classList.contains('sb-collapsed'));
    } else if (e.target.closest('[data-sidebar-open]')) {
      setOpen(true);
    } else if (e.target.closest('[data-sidebar-close]')) {
      setOpen(false);
    }
  });

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && root.classList.contains('sb-open')) setOpen(false);
  });

  // En repassant sur grand écran, on referme le tiroir mobile.
  window.matchMedia('(min-width: 992px)').addEventListener('change', function (mq) {
    if (mq.matches) setOpen(false);
  });

  setCollapsed(root.classList.contains('sb-collapsed'));
})();
