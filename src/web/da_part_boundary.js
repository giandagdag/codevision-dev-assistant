// G15 L3: a hand-written React error boundary (no build tool, no library).
// Dash puts its own boundary around every component. When a component throws, Dash's boundary
// calls "revert", which puts the last address change back and makes the page draw again (the
// redraw loop of CVDA-2026-0019). So each component type is wrapped in this boundary first: the
// throw stops at the part that threw, which shows the DA-E message. The page above it, the home
// shell and the address component keep their place, and nothing is reverted or redrawn.
(function () {
  var React = window.React;
  // Same words as BROWSER_ERROR_TEXT in da_part_boundary.py (the per-component boundary has no prop).
  var DEFAULT_TEXT = "Part of this page could not be drawn ({code}). Your work is saved. Send this " +
    "code and the browser console lines to the Developer Assistant team.";

  class Boundary extends React.Component {
    constructor(props) {
      super(props);
      this.state = { code: null };
    }
    static getDerivedStateFromError() {
      return { code: "DA-E-" + Math.random().toString(16).slice(2, 6).toUpperCase() };
    }
    componentDidCatch(error) {
      console.error("Page part failed (" + this.state.code + ")", error);
    }
    render() {
      if (this.state.code) {
        var text = String(this.props.message || DEFAULT_TEXT).replace("{code}", this.state.code);
        return React.createElement(
          "div", { "data-da-part-error": this.state.code, style: { color: "red" } }, text
        );
      }
      return React.createElement(React.Fragment, null, this.props.children);
    }
  }

  // Test helper only: a part that throws while drawing (G15-2).
  function Thrower() {
    throw new Error("fake part that throws");
  }

  // Dash spreads a list of children as separate arguments; keep that so no "key" warning appears.
  function guard(Original) {
    function Guarded(props) {
      var inner = Array.isArray(props.children)
        ? [Original, props].concat(props.children) : [Original, props];
      return React.createElement(Boundary, null, React.createElement.apply(React, inner));
    }
    Guarded.displayName = "Guarded";
    // The renderer reads these statics (default props, persistence) from the type it draws.
    ["defaultProps", "propTypes", "dashPersistence"].forEach(function (key) {
      if (Original[key] !== undefined) Guarded[key] = Original[key];
    });
    return Guarded;
  }

  function isComponentType(name, value) {
    return /^[A-Z]/.test(name) && (typeof value === "function" || (value && value.$$typeof));
  }

  // The renderer reads window[namespace][type] on every draw, so a proxy there is enough.
  function guardNamespace(name) {
    var original = window[name];
    if (!original) return;
    var cache = {};
    window[name] = new Proxy(original, {
      get: function (target, prop) {
        var value = target[prop];
        if (typeof prop !== "string" || !isComponentType(prop, value)) return value;
        if (!cache[prop]) cache[prop] = guard(value);
        return cache[prop];
      },
    });
  }

  ["dash_mantine_components", "dash_html_components", "dash_core_components", "dash_iconify",
    "dash_table", "dash_cytoscape"].forEach(guardNamespace);
  window.da_part_boundary = {
    PartBoundary: Boundary,
    Thrower: guard(Thrower),
  };
})();
