(name => {
  const shell = document.querySelector('[aria-live]');
  const box = shell.firstElementChild;
  const paint = node => {
    node.style.cssText = 'position:fixed;left:19px;top:17px;width:1px;height:1px;background:#123;pointer-events:none';
    return node;
  };
  switch (name) {
    case 'absent': shell.remove(); break;
    case 'closed': break;
    case 'open': document.querySelector('[data-card]').style.display = 'block'; break;
    case 'child': box.append(paint(document.createElement('i'))); break;
    case 'pseudo': {
      const css = document.createElement('style');
      css.textContent = '[aria-live]>div::after{content:"";position:fixed;left:19px;top:17px;width:1px;height:1px;background:#123;pointer-events:none}';
      document.head.append(css);
      break;
    }
    case 'no_pointer_fill': shell.style.background = '#345'; break;
    case 'closed_shadow': {
      const shadow = box.attachShadow({mode:'closed'});
      shadow.append(document.createElement('slot'), paint(document.createElement('i')));
      break;
    }
    case 'missing_input': document.querySelector('textarea').remove(); break;
    case 'missing_char_count': document.querySelector('output').firstElementChild.remove(); break;
    case 'missing_word_count': document.querySelector('output').lastElementChild.remove(); break;
    default: throw new Error('FIXTURE');
  }
})
