(() => {
  'use strict';
  const $=(selector,root=document)=>root.querySelector(selector);
  const $$=(selector,root=document)=>[...root.querySelectorAll(selector)];
  const menu=$('.admin-mobile-toggle');
  menu?.addEventListener('click',()=>{const open=$('.admin-sidebar').classList.toggle('open');menu.setAttribute('aria-expanded',String(open));});
  document.addEventListener('click',event=>{if(!event.target.closest('.admin-sidebar')&&!event.target.closest('.admin-mobile-toggle')){$('.admin-sidebar')?.classList.remove('open');menu?.setAttribute('aria-expanded','false');}});
  document.addEventListener('keydown',event=>{if(event.key==='Escape'){$('.admin-sidebar')?.classList.remove('open');menu?.setAttribute('aria-expanded','false');}});
  $$('form[data-confirm]').forEach(form=>form.addEventListener('submit',event=>{if(!confirm(form.dataset.confirm))event.preventDefault();}));
  $$('[data-image-preview]').forEach(input=>input.addEventListener('change',()=>{
    const file=input.files[0];if(!file)return;
    if(file.size>5*1024*1024){alert('حجم تصویر باید کمتر از ۵ مگابایت باشد.');input.value='';return;}
    if(!['image/png','image/jpeg','image/webp'].includes(file.type)){alert('فقط تصویر PNG، JPG یا WebP انتخاب کنید.');input.value='';return;}
    const image=document.getElementById(input.dataset.imagePreview);const url=URL.createObjectURL(file);image.src=url;
    image.addEventListener('load',()=>URL.revokeObjectURL(url),{once:true});
    const path=input.closest('form').querySelector('[name="image"],[name="cover"]');if(path)path.value='';
  }));
  // A submit lock avoids duplicate administrative writes from impatient double-clicks.
  $$('form[method="post"]').forEach(form=>form.addEventListener('submit',event=>{
    if(event.defaultPrevented)return;
    setTimeout(()=>{const button=$('button[type=submit]',form);if(button && form.checkValidity()){button.disabled=true;button.style.opacity='.65';}},0);
  }));
  window.addEventListener('pageshow',()=>$$('button[type=submit]').forEach(button=>{button.disabled=false;button.style.opacity='';}));
})();
