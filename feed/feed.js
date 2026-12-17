(() => {
  const feed = document.querySelector('#official-feed');
  if (!feed) return;

  const viewport = feed.querySelector('.feed-viewport');
  const cards = [...feed.querySelectorAll('.feed-card')];
  const tabs = [...feed.querySelectorAll('.feed-tab')];
  const prev = feed.querySelector('.feed-arrow-prev');
  const next = feed.querySelector('.feed-arrow-next');
  const count = feed.querySelector('#feed-count');
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  const step = () => {
    const card = cards.find(card => !card.hidden) || cards[0];
    return card ? card.getBoundingClientRect().width + 12 : 312;
  };

  const syncArrows = () => {
    const max = Math.max(0, viewport.scrollWidth - viewport.clientWidth);
    prev.disabled = viewport.scrollLeft <= 1 || max <= 1;
    next.disabled = viewport.scrollLeft >= max - 1;
  };

  const scrollByCard = direction => {
    viewport.scrollBy({
      left: direction * step(),
      behavior: reduceMotion ? 'auto' : 'smooth'
    });
  };

  prev.addEventListener('click', () => scrollByCard(-1));
  next.addEventListener('click', () => scrollByCard(1));
  viewport.addEventListener('scroll', syncArrows, { passive: true });

  tabs.forEach(tab => {
    tab.addEventListener('click', () => {
      const filter = tab.dataset.feedFilter;
      tabs.forEach(button => {
        const selected = button === tab;
        button.classList.toggle('on', selected);
        button.setAttribute('aria-pressed', selected ? 'true' : 'false');
      });

      let visible = 0;
      cards.forEach(card => {
        const show = filter === '全部' || card.dataset.category === filter;
        card.hidden = !show;
        if (show) visible += 1;
      });

      count.textContent = String(visible);
      viewport.scrollTo({ left: 0, behavior: 'auto' });
      requestAnimationFrame(syncArrows);
    });
  });

  if ('ResizeObserver' in window) {
    new ResizeObserver(syncArrows).observe(viewport);
  } else {
    window.addEventListener('resize', syncArrows);
  }
  requestAnimationFrame(syncArrows);
})();

(() => {
  const section = document.querySelector('#language-exams');
  if (!section) return;

  const cards = [...section.querySelectorAll('.exam-card')];
  const tabs = [...section.querySelectorAll('.exam-tab')];
  const count = section.querySelector('#exam-count');

  tabs.forEach(tab => {
    tab.addEventListener('click', () => {
      const filter = tab.dataset.examFilter;
      tabs.forEach(button => {
        const selected = button === tab;
        button.classList.toggle('on', selected);
        button.setAttribute('aria-pressed', selected ? 'true' : 'false');
      });

      let visible = 0;
      cards.forEach(card => {
        const show = filter === 'all' || card.dataset.examLang === filter;
        card.hidden = !show;
        if (show) visible += 1;
      });
      count.textContent = String(visible);
    });
  });
})();
