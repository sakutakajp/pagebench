(() => {
  const views=document.querySelectorAll('section.ja-tools-preview');
  if(views.length!==1 || views[0].getAttribute('aria-busy')!=='false' ||
     views[0].querySelector('[role="alert"],[role="status"]'))return false;
  const images=views[0].querySelectorAll('.ja-tools-preview-stage img[data-testid="tool-preview"]');
  if(images.length!==1)return false;
  const image=images[0], box=image.getBoundingClientRect();
  return image.isConnected && image.complete && image.naturalWidth>0 && image.naturalHeight>0 &&
    image.getAttribute('src')===image.currentSrc && image.currentSrc.startsWith('data:image/svg+xml;charset=utf-8,') &&
    box.width>0 && box.height>0 && image.checkVisibility({opacityProperty:true,visibilityProperty:true});
})()
