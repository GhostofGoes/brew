/*
 * Two small helps for reading, on every page.
 *
 * A table that is wider than the text scrolls sideways, and a phone shows no scrollbar for
 * it. So the side where the table goes on fades out.
 *
 * A browser may break a line after any hyphen, and most hostnames have one. So a short name
 * in the text stays on one line. A longer one can still break, because it might not fit on
 * a phone. In a table, the stylesheet keeps every name whole.
 */
(() => {
  "use strict";

  const WHOLE = 28; // characters: a name this long fits in a nested list on a phone
  const TABLE = ".md-typeset__scrollwrap"; // the theme puts each table into one
  const NAME = ".md-typeset :is(p, li, dt, dd, summary, figcaption) code";

  /** Fade the sides of a table that have more of it. */
  function mark(table) {
    const right = table.scrollWidth - table.clientWidth - table.scrollLeft;
    table.classList.toggle("cm-more-left", table.scrollLeft > 1);
    table.classList.toggle("cm-more-right", right > 1);
  }

  // This also sees a table for the first time, and one in a tab or a fold that opens.
  const sizes = new ResizeObserver((entries) => entries.forEach((entry) => mark(entry.target)));

  function look(root) {
    const found = (selector) => [...(root.matches(selector) ? [root] : []), ...root.querySelectorAll(selector)];
    found(TABLE).forEach((table) => sizes.observe(table));
    for (const name of found(NAME)) {
      if (name.textContent.length <= WHOLE && !name.closest("pre")) {
        name.classList.add("cm-whole");
      }
    }
  }

  // A scroll does not bubble, but it can be caught on its way down.
  document.addEventListener(
    "scroll",
    (event) => {
      if (event.target instanceof Element && event.target.matches(TABLE)) {
        mark(event.target);
      }
    },
    { capture: true, passive: true },
  );

  // The theme wraps the tables after the page loads, and a navigation inside the site
  // replaces the page. So watch for what it adds.
  new MutationObserver((records) => {
    for (const record of records) {
      record.addedNodes.forEach((node) => node instanceof Element && look(node));
    }
  }).observe(document.body, { childList: true, subtree: true });
  look(document.body);
})();
