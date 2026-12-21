(() => {
  'use strict';
  document.querySelectorAll('[data-sort]').forEach(link => {
    const url = new URL(location.href); url.searchParams.set('sort',link.dataset.sort);url.searchParams.delete('page');link.href=url.pathname+url.search;
  });
})();
