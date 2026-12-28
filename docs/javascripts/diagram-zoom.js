/*
 * Enlarge a diagram. Every Mermaid diagram gets an "Enlarge diagram" button that opens it
 * over the whole window. There, the buttons, the keys + - 0, and Ctrl + wheel (or a pinch)
 * zoom, and a drag or the wheel moves the diagram. Esc closes it. A click on a node still
 * follows the node's link.
 *
 * The theme draws a diagram into a closed shadow root, so this script cannot read the
 * drawing. It scales the diagram's own element instead, and it never moves that element in
 * the document: the diagram keeps the fonts and colors that it inherits.
 */
(() => {
  "use strict";

  const STEP = 1.25; // one press of a zoom button
  const MIN = 0.25;
  const MAX = 8;
  const WHOLE_MAX = 3; // a small diagram that fits in the window opens no larger than this
  const WIDE_MAX = 2; // a diagram that is taller than the window opens no larger than this
  const DRAG_AFTER = 5; // pixels of movement that make a press a drag

  const ICONS = {
    enlarge: '<path d="M15 3h6v6"/><path d="m21 3-7 7"/><path d="m3 21 7-7"/><path d="M9 21H3v-6"/>',
    out: '<path d="M5 12h14"/>',
    in: '<path d="M5 12h14"/><path d="M12 5v14"/>',
    close: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
  };

  /** The viewer that is open, if one is. */
  let current = null;

  function control(label, content, action) {
    const node = document.createElement("button");
    node.type = "button";
    node.className = "cm-diagram__button";
    node.title = label;
    node.setAttribute("aria-label", label);
    if (content in ICONS) {
      node.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[content]}</svg>`;
    } else {
      node.textContent = content;
    }
    node.addEventListener("click", action);
    return node;
  }

  function element(name) {
    const node = document.createElement("div");
    node.className = name;
    return node;
  }

  /** Put a diagram in a frame that can open, with the button that opens it. */
  function frame(host) {
    if (host.closest(".cm-diagram")) {
      return;
    }
    const outer = element("cm-diagram");
    const layer = element("cm-diagram__layer");
    const bar = element("cm-diagram__bar");
    const view = element("cm-diagram__view");
    const stage = element("cm-diagram__stage");
    const level = element("cm-diagram__level");
    level.setAttribute("aria-live", "polite");
    const viewer = { outer, layer, view, stage, host, level, scale: 1, width: 0, height: 0 };

    const enlarge = control("Enlarge diagram", "enlarge", () => open(viewer));
    enlarge.classList.add("cm-diagram__enlarge");
    viewer.enlarge = enlarge;
    viewer.close = control("Close (Esc)", "close", () => close());
    bar.append(
      enlarge,
      control("Zoom out (-)", "out", () => zoom(viewer, 1 / STEP)),
      level,
      control("Zoom in (+)", "in", () => zoom(viewer, STEP)),
      control("Fit to the window (0)", "Fit", () => fit(viewer)),
      viewer.close,
    );

    host.replaceWith(outer);
    stage.append(host);
    view.append(stage);
    layer.append(bar, view);
    outer.append(layer);
    pan(viewer);
    view.addEventListener("wheel", (event) => wheel(viewer, event), { passive: false });
  }

  function open(viewer) {
    if (current) {
      close();
    }
    const { outer, layer, host, stage } = viewer;
    const box = host.getBoundingClientRect();
    viewer.width = box.width;
    viewer.height = box.height;
    // The layer leaves the page while it is open. The frame keeps its place.
    outer.style.minHeight = `${outer.getBoundingClientRect().height}px`;
    host.style.width = `${viewer.width}px`;
    stage.style.width = `${viewer.width}px`;
    stage.style.height = `${viewer.height}px`;
    layer.classList.add("cm-diagram__layer--open");
    layer.setAttribute("role", "dialog");
    layer.setAttribute("aria-label", "Diagram, enlarged");
    if (typeof layer.showPopover === "function") {
      // The top layer of the browser: over the header, whatever the diagram sits inside.
      layer.setAttribute("popover", "manual");
      layer.showPopover();
    }
    document.documentElement.classList.add("cm-diagram-open");
    current = viewer;
    start(viewer);
    viewer.close.focus({ preventScroll: true });
  }

  function close() {
    const viewer = current;
    if (!viewer) {
      return;
    }
    const { outer, layer, host, stage, view } = viewer;
    current = null;
    if (layer.hasAttribute("popover")) {
      layer.hidePopover();
      layer.removeAttribute("popover");
    }
    layer.classList.remove("cm-diagram__layer--open");
    layer.removeAttribute("role");
    layer.removeAttribute("aria-label");
    document.documentElement.classList.remove("cm-diagram-open");
    for (const node of [host, stage, outer]) {
      node.removeAttribute("style");
    }
    view.scrollTo(0, 0);
    viewer.enlarge.focus({ preventScroll: true });
  }

  /** Draw the diagram at one scale, and keep the point (x, y) of the window where it is. */
  function draw(viewer, scale, x, y) {
    const { view, stage, host, level } = viewer;
    const before = stage.getBoundingClientRect();
    const next = Math.min(MAX, Math.max(MIN, scale));
    const pointX = ((x ?? before.left + before.width / 2) - before.left) / viewer.scale;
    const pointY = ((y ?? before.top + before.height / 2) - before.top) / viewer.scale;
    viewer.scale = next;
    host.style.transform = `scale(${next})`;
    stage.style.width = `${viewer.width * next}px`;
    stage.style.height = `${viewer.height * next}px`;
    level.textContent = `${Math.round(next * 100)}%`;
    const after = stage.getBoundingClientRect();
    view.scrollLeft += after.left + pointX * next - (x ?? before.left + before.width / 2);
    view.scrollTop += after.top + pointY * next - (y ?? before.top + before.height / 2);
  }

  function zoom(viewer, factor, x, y) {
    if (x === undefined) {
      const box = viewer.view.getBoundingClientRect();
      x = box.left + box.width / 2;
      y = box.top + box.height / 2;
    }
    draw(viewer, viewer.scale * factor, x, y);
  }

  /** The scales at which the diagram is as wide as the window, and as tall. */
  function room(viewer) {
    const style = getComputedStyle(viewer.view);
    const inside = (size, a, b) => Math.max(1, size - parseFloat(a) - parseFloat(b));
    return {
      across: inside(viewer.view.clientWidth, style.paddingLeft, style.paddingRight) / viewer.width,
      down: inside(viewer.view.clientHeight, style.paddingTop, style.paddingBottom) / viewer.height,
    };
  }

  function show(viewer, scale) {
    viewer.scale = 1;
    draw(viewer, scale);
    viewer.view.scrollTo(0, 0);
  }

  /** Show the whole diagram. For a tall one, that is smaller than on the page. */
  function fit(viewer) {
    const { across, down } = room(viewer);
    show(viewer, Math.min(across, down, WHOLE_MAX));
  }

  /** Open larger than on the page: whole if that is larger, else as wide as the window. */
  function start(viewer) {
    const { across, down } = room(viewer);
    const whole = Math.min(across, down);
    show(viewer, whole >= 1 ? Math.min(whole, WHOLE_MAX) : Math.max(1, Math.min(across, WIDE_MAX)));
  }

  /** Ctrl + wheel and a pinch zoom. A plain wheel scrolls, which the browser does itself. */
  function wheel(viewer, event) {
    if (current !== viewer || !(event.ctrlKey || event.metaKey)) {
      return;
    }
    event.preventDefault();
    const turn = Math.max(-50, Math.min(50, event.deltaY));
    zoom(viewer, Math.exp(-turn * 0.005), event.clientX, event.clientY);
  }

  /** A drag with the mouse moves the diagram. A press that does not move is a click. */
  function pan(viewer) {
    const { view } = viewer;
    let start = null;
    let dragged = false;
    view.addEventListener("pointerdown", (event) => {
      if (current !== viewer || event.pointerType !== "mouse" || event.button !== 0) {
        return;
      }
      start = { x: event.clientX, y: event.clientY, left: view.scrollLeft, top: view.scrollTop };
      dragged = false;
    });
    view.addEventListener("pointermove", (event) => {
      if (!start) {
        return;
      }
      const x = event.clientX - start.x;
      const y = event.clientY - start.y;
      if (!dragged && Math.hypot(x, y) < DRAG_AFTER) {
        return;
      }
      if (!dragged) {
        dragged = true;
        view.setPointerCapture(event.pointerId);
        view.classList.add("cm-diagram__view--drag");
      }
      view.scrollLeft = start.left - x;
      view.scrollTop = start.top - y;
    });
    const end = () => {
      start = null;
      view.classList.remove("cm-diagram__view--drag");
    };
    view.addEventListener("pointerup", end);
    view.addEventListener("pointercancel", end);
    // The click that ends a drag must not follow the link of the node under it.
    view.addEventListener(
      "click",
      (event) => {
        if (dragged) {
          dragged = false;
          event.preventDefault();
          event.stopPropagation();
        }
      },
      true,
    );
  }

  document.addEventListener("keydown", (event) => {
    if (!current || event.ctrlKey || event.metaKey || event.altKey) {
      return;
    }
    const keys = {
      Escape: () => close(),
      "+": () => zoom(current, STEP),
      "=": () => zoom(current, STEP),
      "-": () => zoom(current, 1 / STEP),
      0: () => fit(current),
    };
    if (event.key in keys) {
      event.preventDefault();
      keys[event.key]();
    }
  });

  // Keep the keyboard inside the open diagram: the page behind it is hidden.
  document.addEventListener("focusin", (event) => {
    if (current && !current.layer.contains(event.target)) {
      current.close.focus();
    }
  });

  window.addEventListener("resize", () => {
    if (current) {
      start(current);
    }
  });

  // The theme draws a diagram some time after the page loads, and again after each
  // navigation inside the site. So watch for the elements that it adds.
  const drawn = (node) => node instanceof HTMLDivElement && node.classList.contains("mermaid");
  new MutationObserver((records) => {
    for (const record of records) {
      for (const node of record.addedNodes) {
        if (drawn(node)) {
          frame(node);
        } else if (node instanceof Element) {
          node.querySelectorAll("div.mermaid").forEach(frame);
        }
      }
      // A navigation inside the site removes an open diagram with its page.
      if (current && !current.layer.isConnected) {
        current = null;
        document.documentElement.classList.remove("cm-diagram-open");
      }
    }
  }).observe(document.body, { childList: true, subtree: true });
  document.querySelectorAll("div.mermaid").forEach(frame);
})();
