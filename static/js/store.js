/* Sarv System — framework-free, progressively enhanced storefront. */
(() => {
  'use strict';
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const fa = value => String(value).replace(/,/g, '٬').replace(/\d/g, n => '۰۱۲۳۴۵۶۷۸۹'[n]);
  const number = value => fa(Math.round(Number(value) || 0).toLocaleString('en-US'));
  const currency = value => `${number(value)} تومان`;
  const normalize = value => String(value).replace(/[۰-۹]/g, n => String('۰۱۲۳۴۵۶۷۸۹'.indexOf(n))).replace(/[٠-٩]/g, n => String('٠١٢٣٤٥٦٧٨٩'.indexOf(n)));
  const icon = name => `<svg class="icon" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><use href="#i-${name}"></use></svg>`;
  const escape = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
  const read = (key, fallback, storage = localStorage) => { try { return JSON.parse(storage.getItem(key)) ?? fallback; } catch { return fallback; } };
  const write = (key, value, storage = localStorage) => { try { storage.setItem(key, JSON.stringify(value)); } catch { /* Private browsing can disable storage. */ } };
  const csrf = $('meta[name="csrf-token"]')?.content || '';
  let config = {freeShipping: 15000000, shippingCost: 350000, saleEnds: ''};
  try { config = {...config, ...JSON.parse($('#store-config')?.textContent || '{}')}; } catch { /* Server defaults remain usable. */ }
  const rawCart = read('sarv.cart.v1', []);
  let cart = (Array.isArray(rawCart) ? rawCart : []).filter(row => row && Number.isInteger(Number(row.id)) && Number(row.id) > 0)
    .map(row => ({id: Number(row.id), quantity: Math.min(20, Math.max(1, parseInt(normalize(row.quantity), 10) || 1))})).slice(0, 40);
  const rawWishes = read('sarv.wishes.v1', []);
  let wishes = new Set((Array.isArray(rawWishes) ? rawWishes : []).filter(id => Number.isInteger(Number(id))).map(Number));
  const cache = new Map();
  let coupon = read('sarv.coupon.v1', '', sessionStorage);
  let latestQuote = null;
  let quoteVersion = 0;
  const rememberProducts = items => items.forEach(item => cache.set(item.id, item));
  const cartQuantity = () => cart.reduce((sum, row) => sum + row.quantity, 0);
  const localSubtotal = () => cart.reduce((sum, row) => sum + (cache.get(row.id)?.price || 0) * row.quantity, 0);

  async function api(url, options = {}) {
    const response = await fetch(url, {
      credentials: 'same-origin', ...options,
      headers: {'Accept': 'application/json', ...(options.body ? {'Content-Type':'application/json', 'X-CSRF-Token':csrf} : {}), ...options.headers}
    });
    let data;
    try { data = await response.json(); } catch { throw new Error('پاسخ سرور معتبر نیست. اتصال را بررسی کنید.'); }
    if (!response.ok || !data.ok) throw new Error(data.error || 'انجام درخواست ممکن نشد.');
    return data;
  }
  const post = (url, body) => api(url, {method:'POST', body:JSON.stringify(body)});

  function toast(message, error = false) {
    const node = document.createElement('div');
    node.className = `toast${error ? ' error' : ''}`;
    node.innerHTML = icon(error ? 'circle-alert' : 'circle-check');
    const text = document.createElement('span'); text.textContent = message; node.append(text);
    $('#toast-region').append(node);
    setTimeout(() => node.remove(), error ? 6000 : 3800);
  }
  function openDialog(dialog) {
    if (!dialog.open) dialog.showModal();
    document.body.classList.add('modal-open');
  }
  $$('dialog').forEach(dialog => {
    dialog.addEventListener('close', () => { if (!$('dialog[open]')) document.body.classList.remove('modal-open'); });
    dialog.addEventListener('click', event => {
      if (event.target !== dialog) return;
      const r = dialog.getBoundingClientRect();
      if (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom) dialog.close();
    });
  });
  function showInfo(title, body) {
    $('#info-title').textContent = title; $('#info-body').textContent = body; openDialog($('#info-dialog'));
  }
  $$('[data-trust]').forEach(button => button.addEventListener('click', () => showInfo('نماد اعتماد فروشگاه', 'این جایگاه برای نماد رسمی فروشگاه است. تا زمان دریافت و درج مجوز واقعی، هیچ گواهی یا تأییدیه‌ای ادعا نمی‌شود. پس از دریافت نماد، مدیر فروشگاه می‌تواند کد رسمی را جایگزین کند.')));
  $$('[data-social]').forEach(button => button.addEventListener('click', () => showInfo('راه‌های ارتباط با سرو', 'نشانی رسمی این شبکه هنوز تنظیم نشده است. از صفحهٔ تماس با ما یا شمارهٔ پشتیبانی فروشگاه استفاده کنید.')));

  function syncCounters() {
    $$('[data-cart-count]').forEach(node => { node.textContent = fa(cartQuantity()); });
    $$('[data-cart-total]').forEach(node => { node.textContent = currency(latestQuote?.subtotal ?? localSubtotal()); });
    $$('[data-wish-count]').forEach(node => { node.textContent = fa(wishes.size); node.hidden = !wishes.size; });
    $$('[data-wish]').forEach(button => {
      const active = wishes.has(Number(button.dataset.wish));
      button.setAttribute('aria-pressed', String(active));
      const name = cache.get(Number(button.dataset.wish))?.name || 'محصول';
      button.setAttribute('aria-label', `${active ? 'حذف از' : 'افزودن به'} علاقه‌مندی‌ها: ${name}`);
    });
    const total = latestQuote?.subtotal ?? localSubtotal();
    if ($('#shipping-meter')) {
      $('#shipping-meter').style.width = `${Math.min(100, total / config.freeShipping * 100)}%`;
      $('#shipping-message').textContent = total >= config.freeShipping ? 'خرید شما شامل ارسال رایگان است.' : `${currency(Math.max(0, config.freeShipping-total))} تا ارسال رایگان`;
    }
  }
  function saveCart() {
    write('sarv.cart.v1', cart); syncCounters(); renderCart();
    document.dispatchEvent(new CustomEvent('cart:updated'));
  }
  async function ensureProducts() {
    const missing = cart.filter(row => !cache.has(row.id)).map(row => row.id);
    if (missing.length) {
      const data = await api(`/api/products?ids=${missing.join(',')}&limit=40`);
      rememberProducts(data.products);
      const valid = new Set(data.products.map(p => p.id));
      const before = cart.length;
      cart = cart.filter(row => valid.has(row.id));
      if (cart.length !== before) { write('sarv.cart.v1', cart); toast('کالاهای ناموجود از سبد حذف شدند؛ سبد را بررسی کنید.', true); }
    }
    return cart.map(row => ({...cache.get(row.id), ...row})).filter(row => row.name);
  }
  async function getQuote(lock = false) {
    const version = ++quoteVersion;
    if (!cart.length) { latestQuote = null; renderCart(); renderPageCart(); renderCheckoutSummary(); syncCounters(); return null; }
    try {
      const result = await post('/api/quote', {items:cart, coupon});
      if (version !== quoteVersion) return latestQuote;
      latestQuote = result; rememberProducts(result.items);
      renderCart(); renderPageCart(); renderCheckoutSummary(); syncCounters();
      return result;
    } catch (error) {
      if (version !== quoteVersion) return null;
      if (lock) throw error;
      latestQuote = null;
      await ensureProducts().catch(() => {});
      renderCart(error.message); renderPageCart(error.message); renderCheckoutSummary(error.message); syncCounters();
      return null;
    }
  }
  function cartItemHTML(item) {
    return `<article class="cart-item" data-cart-row="${item.id}"><img src="/static/${escape(item.image)}" alt="${escape(item.name)}" width="77" height="88"><div class="cart-item-info"><h3><a href="/product/${escape(item.slug || '')}">${escape(item.name)}</a></h3><div class="unit-price">${currency(item.price)}</div><div class="cart-item-controls"><div class="quantity-control"><button type="button" data-quantity="1" data-id="${item.id}" aria-label="افزایش تعداد">${icon('plus')}</button><output aria-label="تعداد">${fa(item.quantity)}</output><button type="button" data-quantity="-1" data-id="${item.id}" aria-label="کاهش تعداد">${icon('minus')}</button></div><strong class="cart-item-total">${number(item.price*item.quantity)}</strong><button class="remove-item" data-remove="${item.id}" aria-label="حذف ${escape(item.name)}">${icon('trash-2')}</button></div></div></article>`;
  }
  function emptyHTML(title = 'سبد خرید شما خالی است', description = 'از میان تجهیزات دیجیتال، انتخاب‌های خود را پیدا کنید.') {
    return `<div class="empty-state">${icon('shopping-basket')}<h3>${title}</h3><p>${description}</p><a class="button button-green" href="/shop">رفتن به فروشگاه ${icon('arrow-left')}</a></div>`;
  }
  function renderCart(error = '') {
    const root = $('#cart-items'); if (!root) return;
    if (!cart.length) { root.innerHTML = emptyHTML(); $('.drawer-footer').hidden = true; return; }
    $('.drawer-footer').hidden = false;
    const items = latestQuote?.items || cart.map(row => ({...cache.get(row.id), ...row})).filter(p => p.name);
    root.innerHTML = items.length ? items.map(cartItemHTML).join('') : `<div class="empty-state">${icon('loader-circle')}<p>دریافت اطلاعات سبد…</p></div>`;
    if (error) { const note = document.createElement('p'); note.className = 'form-error'; note.textContent = error; root.prepend(note); }
  }
  function renderPageCart(error = '') {
    const root = $('#cart-page-items'); if (!root) return;
    if (!cart.length) { root.innerHTML = emptyHTML(); return; }
    const items = latestQuote?.items || cart.map(row => ({...cache.get(row.id), ...row})).filter(p => p.name);
    root.innerHTML = items.length ? items.map(cartItemHTML).join('') : emptyHTML('دریافت اطلاعات سبد', 'چند لحظه صبر کنید.');
    if (error) { const note = document.createElement('p'); note.className = 'form-error'; note.textContent = error; root.prepend(note); }
  }
  function renderCheckoutSummary(error = '') {
    const root = $('#checkout-summary'); if (!root) return;
    const submit = $('#checkout-submit');
    if (!cart.length) {
      root.innerHTML = emptyHTML(); if (submit) submit.disabled = true; return;
    }
    const q = latestQuote;
    const items = q?.items || cart.map(row => ({...cache.get(row.id), ...row})).filter(p => p.name);
    root.innerHTML = `<h2>${icon('receipt-text')}خلاصهٔ سفارش</h2><div class="summary-items">${items.map(item => `<div class="summary-item"><img src="/static/${escape(item.image)}" alt="${escape(item.name)}" width="52" height="57"><div><h3>${escape(item.name)}</h3><small>${fa(item.quantity)} عدد</small></div><strong>${number(item.price*item.quantity)}</strong></div>`).join('')}</div><form id="coupon-form" class="coupon-form"><label class="sr-only" for="coupon-code">کد تخفیف</label><input id="coupon-code" name="coupon" placeholder="کد تخفیف دارید؟" value="${escape(coupon)}" maxlength="40" autocomplete="off"><button type="submit">اعمال</button></form><p id="coupon-message" class="coupon-message" role="status">${q?.coupon ? 'کد تخفیف اعمال شد.' : ''}</p><div class="summary-line"><span>جمع کالاها</span><strong>${q ? currency(q.subtotal) : 'در حال محاسبه'}</strong></div><div class="summary-line"><span>هزینه ارسال</span><strong>${q ? q.shipping ? currency(q.shipping) : 'رایگان' : '—'}</strong></div><div class="summary-line discount"><span>تخفیف</span><strong>${q ? currency(q.discount) : '—'}</strong></div><div class="summary-line total"><span>مبلغ قابل پرداخت</span><strong>${q ? currency(q.total) : '—'}</strong></div><button id="checkout-submit" class="button button-orange" type="submit" form="checkout-form" ${!q || error ? 'disabled' : ''}>ثبت نهایی سفارش ${icon('arrow-left')}</button><p class="secure-note">${icon('lock-keyhole')}قیمت و موجودی توسط سرور تأیید می‌شود</p>`;
    if (error) { const note = document.createElement('p'); note.className = 'form-error'; note.textContent = error; root.prepend(note); }
  }
  async function addToCart(id, quantity = 1, button = null) {
    id = Number(id);
    if (!Number.isInteger(id) || id < 1) return;
    const old = cart.find(row => row.id === id);
    if ((old?.quantity || 0) + quantity > 20) { toast('حداکثر تعداد هر کالا ۲۰ عدد است.', true); return; }
    if (!old && cart.length >= 40) { toast('حداکثر ۴۰ نوع کالا در هر سفارش مجاز است.', true); return; }
    if (old) old.quantity += quantity; else cart.push({id, quantity});
    saveCart();
    if (button) { button.classList.add('added'); setTimeout(() => button.classList.remove('added'), 850); }
    toast('محصول به سبد خرید اضافه شد.');
    await getQuote();
  }
  async function changeQuantity(id, delta) {
    const row = cart.find(item => item.id === id); if (!row) return;
    const next = row.quantity + delta;
    if (next > 20) { toast('حداکثر تعداد هر کالا ۲۰ عدد است.', true); return; }
    if (next < 1) { cart = cart.filter(item => item.id !== id); } else row.quantity = next;
    saveCart(); await getQuote();
  }
  document.addEventListener('click', async event => {
    const close = event.target.closest('[data-close-dialog]'); if (close) { close.closest('dialog')?.close(); return; }
    if (event.target.closest('[data-open-cart]')) { openDialog($('#cart-dialog')); renderCart(); await getQuote(); return; }
    const add = event.target.closest('[data-add]');
    if (add && !add.disabled) {
      const quantity = Math.max(1, Math.min(20, parseInt(normalize($('#detail-quantity')?.value || '1'), 10) || 1));
      await addToCart(add.dataset.add, add.closest('.detail-actions') ? quantity : 1, add); return;
    }
    const wish = event.target.closest('[data-wish]');
    if (wish) {
      const id = Number(wish.dataset.wish);
      if (wishes.has(id)) { wishes.delete(id); toast('از علاقه‌مندی‌ها حذف شد.'); } else { wishes.add(id); toast('به علاقه‌مندی‌ها اضافه شد.'); }
      write('sarv.wishes.v1', [...wishes]); syncCounters();
      if ($('#wishlist-grid')) renderWishlist();
      return;
    }
    const quantity = event.target.closest('[data-quantity]');
    if (quantity) {
      if (quantity.dataset.step) {
        const input = $('#detail-quantity'); input.value = Math.min(20, Math.max(1, (parseInt(input.value,10)||1) + Number(quantity.dataset.quantity)));
      } else await changeQuantity(Number(quantity.dataset.id), Number(quantity.dataset.quantity));
      return;
    }
    const remove = event.target.closest('[data-remove]');
    if (remove) { cart = cart.filter(row => row.id !== Number(remove.dataset.remove)); saveCart(); await getQuote(); toast('کالا از سبد حذف شد.'); return; }
    const social = event.target.closest('[data-copy-order]');
    if (social) {
      try { await navigator.clipboard.writeText(social.dataset.copyOrder); toast('شمارهٔ سفارش کپی شد.'); }
      catch { showInfo('شمارهٔ سفارش', social.dataset.copyOrder); }
    }
  });
  document.addEventListener('submit', async event => {
    if (event.target.id !== 'coupon-form') return;
    event.preventDefault(); coupon = $('#coupon-code').value.trim().toUpperCase(); write('sarv.coupon.v1', coupon, sessionStorage);
    const button = $('button', event.target); button.disabled = true;
    try { const q = await getQuote(true); if ($('#coupon-message')) $('#coupon-message').textContent = q?.coupon ? 'کد تخفیف با موفقیت اعمال شد.' : 'کد تخفیف حذف شد.'; }
    catch (error) { coupon = ''; write('sarv.coupon.v1', coupon, sessionStorage); if ($('#coupon-message')) $('#coupon-message').textContent = error.message; await getQuote(); }
    finally { if (button.isConnected) button.disabled = false; }
  });
  window.addEventListener('storage', event => {
    if (event.key === 'sarv.cart.v1') {
      const rows = read('sarv.cart.v1', []); cart = Array.isArray(rows) ? rows.filter(r => Number.isInteger(r.id) && r.quantity > 0 && r.quantity <= 20).slice(0,40) : [];
      syncCounters(); renderCart(); renderPageCart(); getQuote();
    }
    if (event.key === 'sarv.wishes.v1') { const ids = read('sarv.wishes.v1', []); wishes = new Set(Array.isArray(ids) ? ids.map(Number) : []); syncCounters(); if ($('#wishlist-grid')) renderWishlist(); }
  });

  // Search: keyboard-friendly, debounced, and still works as a plain GET form.
  const search = $('#site-search'); let searchTimer, searchController;
  function closeSearch() { $('#search-results').hidden = true; search.setAttribute('aria-expanded','false'); }
  search?.addEventListener('input', () => {
    clearTimeout(searchTimer); searchController?.abort();
    const q = search.value.trim(); if (q.length < 2) { closeSearch(); return; }
    searchTimer = setTimeout(async () => {
      searchController = new AbortController();
      try {
        const data = await api(`/api/products?q=${encodeURIComponent(q)}&limit=5`, {signal:searchController.signal});
        rememberProducts(data.products);
        $('#search-results').innerHTML = data.products.length ? data.products.map(p => `<a href="/product/${escape(p.slug)}"><img src="/static/${escape(p.image)}" alt="" width="45" height="45"><span><strong>${escape(p.name)}</strong><small>${currency(p.price)}</small></span></a>`).join('') : '<p>محصولی پیدا نشد. عبارت دیگری را جست‌وجو کنید.</p>';
        $('#search-results').hidden = false; search.setAttribute('aria-expanded','true');
      } catch (error) { if (error.name !== 'AbortError') closeSearch(); }
    }, 250);
  });
  search?.addEventListener('keydown', event => {
    if (event.key === 'Escape') closeSearch();
    if (event.key === 'ArrowDown' && !$('#search-results').hidden) { event.preventDefault(); $('#search-results a')?.focus(); }
  });
  $('#search-results')?.addEventListener('keydown', event => {
    const links = $$('#search-results a'); const index = links.indexOf(document.activeElement);
    if (event.key === 'ArrowDown') { event.preventDefault(); links[(index+1)%links.length]?.focus(); }
    if (event.key === 'ArrowUp') { event.preventDefault(); if (index <= 0) search.focus(); else links[index-1].focus(); }
    if (event.key === 'Escape') { closeSearch(); search.focus(); }
  });
  const categoryButton = $('.category-menu-button'), mobileButton = $('.mobile-menu-toggle');
  categoryButton.addEventListener('click', () => { const open = categoryButton.getAttribute('aria-expanded') !== 'true'; categoryButton.setAttribute('aria-expanded',String(open)); $('#category-menu').hidden = !open; });
  mobileButton.addEventListener('click', () => { const open = mobileButton.getAttribute('aria-expanded') !== 'true'; mobileButton.setAttribute('aria-expanded',String(open)); $('#mobile-nav').hidden = !open; });
  document.addEventListener('click', event => {
    if (!event.target.closest('.category-menu-wrap')) { categoryButton.setAttribute('aria-expanded','false'); $('#category-menu').hidden = true; }
    if (!event.target.closest('.site-header')) closeSearch();
    if (!event.target.closest('.mobile-menu-toggle') && !event.target.closest('.mobile-nav')) { mobileButton.setAttribute('aria-expanded','false'); $('#mobile-nav').hidden = true; }
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') { closeSearch(); $('#category-menu').hidden = true; categoryButton.setAttribute('aria-expanded','false'); $('#mobile-nav').hidden = true; mobileButton.setAttribute('aria-expanded','false'); }
  });
  $('.mobile-filter-button')?.addEventListener('click', event => { const open = $('.shop-sidebar').classList.toggle('mobile-open'); event.currentTarget.setAttribute('aria-expanded',String(open)); });
  $$('[data-rail]').forEach(button => button.addEventListener('click', () => $('#category-rail').scrollBy({left:Number(button.dataset.rail)*350,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'})));

  // Home filtering uses actual API data, not placeholder cards.
  let latestCategory = '', latestPage = 1, latestRequest = 0;
  function renderProducts(root, products) {
    const template = $('#product-card-template'); root.replaceChildren();
    if (!products.length) { root.innerHTML = '<div class="empty-state"><h3>محصولی در این دسته نیست</h3><p>دستهٔ دیگری را انتخاب کنید یا همهٔ محصولات را ببینید.</p></div>'; return; }
    products.forEach(p => {
      const node = template.content.firstElementChild.cloneNode(true);
      node.dataset.productId = p.id;
      $$('[data-link]',node).forEach(link => { link.href = `/product/${p.slug}`; });
      $('[data-name]',node).textContent = p.name;
      const image = $('[data-image]',node); image.src = `/static/${p.image}`; image.alt = p.name;
      $('[data-price]',node).textContent = number(p.price);
      $('[data-add]',node).dataset.add = p.id; $('[data-add]',node).disabled = p.stock < 1;
      $('[data-wish]',node).dataset.wish = p.id;
      root.append(node);
    });
    syncCounters();
  }
  async function loadLatest() {
    const root = $('#latest-grid'); if (!root) return;
    const version = ++latestRequest; root.setAttribute('aria-busy','true');
    try {
      const data = await api(`/api/products?limit=4&page=${latestPage}&category=${encodeURIComponent(latestCategory)}`);
      if (version !== latestRequest) return;
      rememberProducts(data.products); renderProducts(root,data.products);
      $$('[data-latest-page]').forEach(button => { const active = Number(button.dataset.latestPage) === latestPage; button.classList.toggle('active',active); button.setAttribute('aria-pressed',String(active)); button.disabled = Number(button.dataset.latestPage) > Math.max(1,data.pages); });
    } catch (error) { if (version === latestRequest) toast(error.message,true); }
    finally { if (version === latestRequest) root.setAttribute('aria-busy','false'); }
  }
  $$('[data-filter]').forEach(button => button.addEventListener('click', () => {
    latestCategory = button.dataset.filter; latestPage = 1;
    $$('[data-filter]').forEach(b => { b.classList.toggle('active',b===button); b.setAttribute('aria-pressed',String(b===button)); }); loadLatest();
  }));
  $$('[data-latest-page]').forEach(button => button.addEventListener('click', () => { latestPage = Number(button.dataset.latestPage); loadLatest(); }));
  document.addEventListener('click', async event => {
    const image = event.target.closest('.latest .product-image');
    if (!image || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    const slug = new URL(image.href,location.origin).pathname.split('/').pop();
    const root = $('#quick-content'); root.innerHTML = '<div class="empty-state"><p>در حال دریافت مشخصات…</p></div>'; openDialog($('#quick-dialog'));
    try {
      const data = await api(`/api/products/${encodeURIComponent(slug)}`); const p = data.product; rememberProducts([p]);
      root.innerHTML = `<div class="quick-product"><img src="/static/${escape(p.image)}" alt="${escape(p.name)}" width="330" height="310"><div><span class="eyebrow">${escape(p.category_name)}</span><h2 id="quick-title">${escape(p.name)}</h2><p>${escape(p.short_description)}</p><div class="current-price"><strong>${number(p.price)}</strong><span>تومان</span></div><span class="stock-status">${icon(p.stock?'package-check':'package')}${p.stock ? `${fa(p.stock)} عدد موجود در انبار` : 'فعلاً ناموجود'}</span><button class="button button-orange" data-add="${p.id}" ${p.stock?'':'disabled'}>افزودن به سبد ${icon('shopping-basket')}</button><p><a class="text-link" href="/product/${escape(p.slug)}">مشاهدهٔ کامل مشخصات ${icon('arrow-left')}</a></p></div></div>`;
    } catch (error) { root.innerHTML = `<div class="empty-state"><h3>دریافت محصول ممکن نشد</h3><p>${escape(error.message)}</p></div>`; }
  });

  async function renderWishlist() {
    const root = $('#wishlist-grid'); if (!root) return;
    if (!wishes.size) { root.innerHTML = `<div class="empty-state">${icon('heart')}<h3>فهرست علاقه‌مندی‌های شما خالی است</h3><p>روی نشان قلب کنار هر محصول بزنید تا اینجا ذخیره شود.</p><a href="/shop" class="button button-green">کشف محصولات ${icon('arrow-left')}</a></div>`; return; }
    try { const data = await api(`/api/products?ids=${[...wishes].join(',')}&limit=48`); rememberProducts(data.products); renderProducts(root,data.products); }
    catch (error) { root.innerHTML = `<p class="form-error">${escape(error.message)}</p>`; }
  }
  // Hero: three real destinations, no automatic motion for reduced-motion users.
  const heroSlides = [config.hero,
    {title:'تجربهٔ بهتر بازی',subtitle:'تجهیزات گیمینگ، متناسب با سبک شما',image:'/static/images/products/controller.png',url:'/shop?category=gaming'},
    {title:'اتصال بدون توقف',subtitle:'راهکارهای مطمئن برای شبکهٔ شما',image:'/static/images/banners/network.png',url:'/shop?category=network'}].filter(Boolean);
  $$('[data-hero-slide]').forEach(button => button.addEventListener('click', () => {
    const slide = heroSlides[Number(button.dataset.heroSlide)]; if (!slide) return;
    $('.hero-copy h1').textContent = slide.title; $('.hero-copy p').textContent = slide.subtitle;
    $('.hero-copy .button').href = slide.url; $('.hero-pc').src = slide.image;
    $('.hero-pc').alt = slide.title;
    $$('.floating-ram').forEach(image => { image.hidden = button.dataset.heroSlide !== '0'; });
    $$('[data-hero-slide]').forEach(b => { b.classList.toggle('active',b===button); b.setAttribute('aria-pressed',String(b===button)); });
  }));
  // Never fabricate a recurring sale: once the configured deadline passes, show zero.
  const rawEnds = String(config.saleEnds || '');
  const ends = rawEnds ? Date.parse(/[Z+]/.test(rawEnds.slice(10)) ? rawEnds : rawEnds+'Z') : 0;
  function updateCountdown() {
    let seconds = ends ? Math.max(0,Math.floor((ends-Date.now())/1000)) : 0;
    const days = Math.floor(seconds/86400); seconds %= 86400;
    const hours = Math.floor(seconds/3600), minutes = Math.floor(seconds%3600/60), secs = seconds%60;
    const pad = n => fa(String(n).padStart(2,'0'));
    $$('[data-countdown]').forEach(node => { node.textContent = `${pad(days*24+hours)} : ${pad(minutes)} : ${pad(secs)}`; });
    $$('[data-countdown-boxes]').forEach(root => { $('[data-days]',root).textContent=pad(days); $('[data-hours]',root).textContent=pad(hours); $('[data-minutes]',root).textContent=pad(minutes); $('[data-seconds]',root).textContent=pad(secs); });
    if (ends && ends <= Date.now() && $('.special-countdown h2')) $('.special-countdown h2').textContent = 'این پیشنهاد به پایان رسید';
  }
  updateCountdown(); setInterval(() => { if (!document.hidden) updateCountdown(); },1000);

  // Accessible product tabs.
  $$('[data-tab]').forEach(button => button.addEventListener('click', () => {
    $$('[data-tab]').forEach(b => { const active = b===button; b.classList.toggle('active',active); b.setAttribute('aria-selected',String(active)); b.tabIndex=active?0:-1; });
    $$('[role=tabpanel]').forEach(panel => { panel.hidden=panel.id!==button.dataset.tab; });
  }));
  $('.tab-buttons')?.addEventListener('keydown', event => {
    if (!['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) return;
    event.preventDefault(); const buttons=$$('[data-tab]'); const index=buttons.indexOf(document.activeElement);
    const next = event.key==='Home'?0:event.key==='End'?buttons.length-1:(index+(event.key==='ArrowLeft'?1:-1)+buttons.length)%buttons.length;
    buttons[next].click(); buttons[next].focus();
  });

  // Public forms: visible pending/success/error states and server-side validation.
  $$('form[data-ajax]').forEach(form => form.addEventListener('submit', async event => {
    event.preventDefault(); if (!form.reportValidity()) return;
    const button = $('button[type=submit]',form); const previous = button.innerHTML;
    button.disabled=true; button.innerHTML=`${icon('loader-circle')} در حال ارسال…`; $('.icon',button).classList.add('loading-icon');
    const data = Object.fromEntries(new FormData(form));
    try {
      const result=await post(form.dataset.ajax,data);
      if (result.redirect) { location.assign(result.redirect); return; }
      toast(result.message || 'درخواست شما ثبت شد.'); form.reset();
      const status=$('.form-status',form); if(status){status.textContent=result.message;status.hidden=false;}
    } catch(error) { toast(error.message,true); }
    finally { button.disabled=false;button.innerHTML=previous; }
  }));
  $('#checkout-form')?.addEventListener('submit', async event => {
    event.preventDefault(); const form=event.currentTarget; if(!form.reportValidity())return;
    if(!cart.length){toast('سبد خرید خالی است.',true);return;}
    const button=$('#checkout-submit'); const previous=button?.innerHTML; if(button){button.disabled=true;button.textContent='در حال ثبت سفارش…';}
    const data=Object.fromEntries(new FormData(form)); data.terms=data.terms==='on';
    data.items=cart;data.coupon=coupon;
    ['phone','postal_code'].forEach(key=>{data[key]=normalize(data[key]).replace(/\D/g,'');});
    const signature=JSON.stringify([cart,coupon,data.payment_method]);
    let attempt=read('sarv.checkout-attempt',null,sessionStorage);
    if(!attempt || attempt.signature!==signature){attempt={signature,key:crypto.randomUUID?crypto.randomUUID():`${Date.now()}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`};write('sarv.checkout-attempt',attempt,sessionStorage);}
    data.idempotency_key=attempt.key;
    try {
      const result=await post('/api/checkout',data);
      cart=[];coupon='';latestQuote=null;write('sarv.cart.v1',cart);write('sarv.coupon.v1','',sessionStorage);sessionStorage.removeItem('sarv.checkout-attempt');syncCounters();
      location.assign(result.redirect);
    } catch(error) {
      toast(error.message,true);if(button){button.disabled=false;button.innerHTML=previous;}await getQuote();
    }
  });

  // Reveal only when supported. Content remains visible if JS fails.
  if ('IntersectionObserver' in window && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
    document.body.classList.add('motion-ready');
    const observer = new IntersectionObserver(entries => entries.forEach(entry => {
      if (entry.isIntersecting) { entry.target.classList.add('visible'); observer.unobserve(entry.target); }
    }), {threshold:0.07,rootMargin:'0px 0px 30px 0px'});
    $$('.reveal').forEach(node => observer.observe(node));
  }
  syncCounters(); renderCart(); renderPageCart(); renderCheckoutSummary();
  if (cart.length) getQuote();
  if ($('#wishlist-grid')) renderWishlist();
})();
