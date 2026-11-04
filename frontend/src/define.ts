/**
 * Define a custom element once Home Assistant's app has set up its element registry.
 *
 * HA's app.js swaps `window.customElements` for a scoped-registry polyfill, and the new registry
 * does not know elements defined before it. This module also loads as an extra module from the
 * page itself, which sometimes runs first: the card then exists but HA reports "Custom element
 * doesn't exist". So inside HA, wait until the `home-assistant` element is defined (by then the
 * polyfill is in place); elsewhere (the dev page) define at once.
 */
export function define(name: string, element: CustomElementConstructor): void {
  const run = () => {
    if (!customElements.get(name)) customElements.define(name, element);
  };
  if (document.querySelector("home-assistant") && !customElements.get("home-assistant")) {
    customElements.whenDefined("home-assistant").then(run);
  } else {
    run();
  }
}
