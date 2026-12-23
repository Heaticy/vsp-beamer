// Load inside the widget HTML, not in the player. No parent DOM access is needed.
(() => {
  'use strict';
  const root = document.documentElement;
  const standalone = window === window.parent;
  const previous = new WeakMap();
  let state = Object.freeze({frame: '', step: 1, totalSteps: 1, active: false,
    theme: root.dataset.theme === 'light' ? 'light' : 'dark'});

  function widgets(scope = document) {
    return Array.from(scope.querySelectorAll('.hypo-widget'));
  }

  function component(host) {
    if (host.localName.includes('-')) return host;
    const child = host.firstElementChild;
    return child && !child.classList.contains('hypo-widget-fallback') ? child : null;
  }

  function dispatch(target, name, detail) {
    target.dispatchEvent(new CustomEvent(name, {detail}));
  }

  function emit(host, name, detail) {
    const child = component(host);
    dispatch(host, name, detail);
    if (child && child !== host) dispatch(child, name, detail);
  }

  function sync(target, kind) {
    const last = previous.get(target);
    if (last === state) return;
    previous.set(target, state);
    const {frame, step, totalSteps, theme, active} = state;
    if (last?.frame !== frame) target.dataset.frame = frame;
    if (last?.totalSteps !== totalSteps) target.dataset.totalSteps = totalSteps;
    if (last?.step !== step) {
      target.dataset.step = step;
      // Some controls use `step` for their own input, not the Beamer overlay.
      if (target.hasAttribute('data-bind-step')) target.setAttribute('step', step);
    }
    if (last?.theme !== theme) {
      target.dataset.theme = theme;
      if (target.localName.includes('-')) target.setAttribute('theme', theme);
      dispatch(target, 'hypo:theme', state);
    }
    if (active !== Boolean(last?.active)) {
      dispatch(target, active ? 'hypo:enter' : 'hypo:leave', state);
      dispatch(target, active ? 'slideenter' : 'slideleave', state);
    }
    if (kind === 'step' || (!last && active && !kind)) {
      dispatch(target, 'hypo:step', state);
      dispatch(target, 'slidestep', state);
    }
  }

  function init(scope = document, kind) {
    for (const host of widgets(scope)) {
      const child = component(host);
      if (host !== child) sync(host, kind);
      if (!child) continue;
      if (child.localName.includes('-') && !customElements.get(child.localName)) {
        // Registration may finish after the player's first message. Replay the
        // current state only to this element, without re-entering its neighbors.
        if (!previous.has(child)) {
          previous.set(child, null);
          customElements.whenDefined(child.localName).then(() => {
            if (host.isConnected && component(host) === child) init(host.parentElement);
          });
        }
        continue;
      }
      if (!previous.get(child) && child.localName.includes('-')) {
        child.hidden = false;
        const fallback = host.querySelector(':scope > .hypo-widget-fallback');
        if (fallback) fallback.hidden = true;
      }
      sync(child, kind);
    }
  }

  function update(kind, data) {
    const {frame = state.frame, step = state.step, totalSteps = state.totalSteps,
      theme = state.theme} = data;
    if ((theme !== 'light' && theme !== 'dark') ||
        (typeof frame !== 'string' && !Number.isSafeInteger(frame)) ||
        !Number.isSafeInteger(step) || !Number.isSafeInteger(totalSteps) ||
        step < 1 || step > totalSteps) return;
    const active = kind === 'enter' || (kind !== 'leave' && state.active);
    const changed = theme !== state.theme;
    state = Object.freeze({frame, step, totalSteps, theme, active});
    if (changed) root.dataset.theme = theme;
    root.dataset.step = step;
    root.dataset.totalSteps = totalSteps;
    init(document, kind);
    if (changed) dispatch(document, 'hypo:theme', state);
    if (kind === 'step') dispatch(document, 'hypo:step', state);
  }

  window.HypoDeck = {
    get theme() { return state.theme; },
    get state() { return state; },
    widgets, emit, init, setTheme(theme) { update('theme', {theme}); }
  };
  window.addEventListener('message', ({source, data}) => {
    // Local file:// frames can have opaque origins; only trust the direct parent.
    if (standalone || source !== window.parent || typeof data?.type !== 'string') return;
    const match = /^vsp-slide-(enter|leave|theme|step)$/.exec(data.type);
    if (match) update(match[1], data);
  });
  // A removed iframe can disappear before the queued leave message runs.
  window.addEventListener('pagehide', () => {
    if (state.active) update('leave', state);
  });
  function ready() {
    root.dataset.theme = state.theme;
    if (standalone) update('enter', state);
    else init();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', ready);
  else ready();
})();
