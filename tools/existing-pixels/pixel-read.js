((urls, fixture) => {
  if (document.images.length > 4096) return urls.map(() => 'DOM_LIMIT');
  const images = Array.from(document.images);
  return urls.map(url => {
    const matches = images.filter(image => image.getAttribute('src') === url);
    if (matches.length === 0) return 'SOURCE_MISSING';
    if (matches.length !== 1) return 'SOURCE_AMBIGUOUS';
    const image = matches[0];
    if (image.currentSrc !== url) return 'SELECTION';
    if (!image.complete) return 'INCOMPLETE';
    if (!(image.naturalWidth > 0 && image.naturalHeight > 0)) return 'INTRINSIC_SIZE';
    if (fixture && (image.naturalWidth !== 16 || image.naturalHeight !== 16)) return 'FIXTURE_SIZE';
    if (!image.checkVisibility({checkOpacity: true, checkVisibilityCSS: true})) return 'VISIBILITY';
    const box = image.getBoundingClientRect();
    if (!(box.width > 0 && box.height > 0)) return 'LAYOUT';
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 16;
    const context = canvas.getContext('2d');
    if (!context) return 'CANVAS_CONTEXT';
    try {
      if (fixture) context.drawImage(image, 0, 0);
      else context.drawImage(image, 0, 0, 16, 16);
    } catch {
      return 'DRAW_FAILED';
    }
    let pixels;
    try {
      pixels = context.getImageData(0, 0, 16, 16).data;
    } catch (error) {
      return error.name === 'SecurityError' ? 'READ_SECURITY' : 'READ_FAILED';
    }
    if (pixels.length !== 1024) return 'SAMPLE_SIZE';
    if (!pixels.some((value, i) => i % 4 === 3 && value > 0)) return 'NO_ALPHA';
    if (fixture) {
      const outside = [49, 139, 78, 255], inside = [32, 64, 192, 255];
      for (let y = 0; y < 16; ++y) {
        for (let x = 0; x < 16; ++x) {
          const center = x >= 4 && x < 12 && y >= 4 && y < 12;
          const expected = center ? inside : outside;
          const offset = 4 * (16 * y + x);
          if (!expected.every((v, i) => pixels[offset + i] === v))
            return center ? 'CENTER_RGBA' : 'BORDER_RGBA';
        }
      }
    }
    return 'MATCH';
  });
})
