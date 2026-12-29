//! Resolve the nearest enclosing shape while walking a GPUI element subtree.
use crate::{GlassContainerShape, GlassGeometry, GlassLayoutDirection, GlassMaterial, GlassShape};
use gpui::{
    AnyElement, App, Bounds, Canvas, Element, ElementId, GlobalElementId, InspectorElementId,
    IntoElement, LayoutId, Pixels, Styled, Window, WindowId, canvas, px,
};
use std::cell::Cell;

type Active = Option<(WindowId, GlassContainerShape)>;

thread_local! {
    // The stack lives on the caller's stack. Nothing is keyed by an element id
    // or retained between frames, and an unwind restores the outer scope.
    static CURRENT: Cell<Active> = const { Cell::new(None) };
}

struct Restore(Active);
impl Drop for Restore {
    fn drop(&mut self) {
        CURRENT.set(self.0);
    }
}

fn enter(id: WindowId, parent: GlassContainerShape) -> Restore {
    Restore(CURRENT.replace(Some((id, parent))))
}

fn nearest(id: WindowId) -> Option<GlassContainerShape> {
    CURRENT
        .get()
        .and_then(|(owner, shape)| (owner == id).then_some(shape))
}

/// Give a subtree a rounded container without drawing a second surface or
/// changing its layout. The closest scope wins, including when nested.
///
/// Wrap the parent element, including its padding, in the scope. Its current
/// layout bounds and the supplied radius determine the descendant contours.
/// Rebuild with a new radius when animating. Set the layout direction on a
/// scope to mirror asymmetric leading and trailing insets.
pub struct GlassCornerScope {
    child: AnyElement,
    radius: Pixels,
    direction: GlassLayoutDirection,
}

impl GlassCornerScope {
    pub fn new(radius: Pixels, child: impl IntoElement) -> Self {
        Self {
            child: child.into_any_element(),
            radius,
            direction: GlassLayoutDirection::default(),
        }
    }

    pub fn direction(mut self, direction: GlassLayoutDirection) -> Self {
        self.direction = direction;
        self
    }

    fn resolve(&self, frame: Bounds<Pixels>, window: &Window) -> GlassContainerShape {
        let geometry = GlassGeometry {
            frame,
            scale_factor: window.scale_factor(),
        };
        let parent = GlassContainerShape::new(geometry, self.radius);
        if self.direction.is_rtl() {
            parent.mirrored()
        } else {
            parent
        }
    }
}

#[cfg(not(gpui_accesskit))]
impl IntoElement for GlassCornerScope {
    type Element = Self;
    fn into_element(self) -> Self {
        self
    }
}

impl Element for GlassCornerScope {
    type RequestLayoutState = ();
    type PrepaintState = GlassContainerShape;
    fn id(&self) -> Option<ElementId> {
        None
    }
    fn source_location(&self) -> Option<&'static std::panic::Location<'static>> {
        None
    }
    fn request_layout(
        &mut self,
        _: Option<&GlobalElementId>,
        _: Option<&InspectorElementId>,
        w: &mut Window,
        cx: &mut App,
    ) -> (LayoutId, ()) {
        (self.child.request_layout(w, cx), ())
    }
    fn prepaint(
        &mut self,
        _: Option<&GlobalElementId>,
        _: Option<&InspectorElementId>,
        bounds: Bounds<Pixels>,
        _: &mut (),
        w: &mut Window,
        cx: &mut App,
    ) -> GlassContainerShape {
        let shape = self.resolve(bounds, w);
        let _restore = enter(w.window_handle().window_id(), shape);
        self.child.prepaint(w, cx);
        shape
    }
    fn paint(
        &mut self,
        _: Option<&GlobalElementId>,
        _: Option<&InspectorElementId>,
        _: Bounds<Pixels>,
        _: &mut (),
        shape: &mut GlassContainerShape,
        w: &mut Window,
        cx: &mut App,
    ) {
        let _restore = enter(w.window_handle().window_id(), *shape);
        self.child.paint(w, cx);
    }
}

impl GlassContainerShape {
    /// The nearest [GlassCornerScope] during prepaint or paint in this window.
    /// For input, retain the resolved shape and frame, not the scope.
    pub fn current(window: &Window) -> Option<Self> {
        nearest(window.window_handle().window_id())
    }
}

fn resolve(
    parent: Option<GlassContainerShape>,
    bounds: Bounds<Pixels>,
    minimum: Pixels,
) -> GlassShape {
    match parent {
        Some(parent) => parent.concentric_shape(bounds, minimum),
        None => {
            let limit = bounds.size.width.min(bounds.size.height) * 0.5;
            GlassShape::ContinuousRoundedRectangle([minimum.min(limit).max(px(0.)); 4])
        }
    }
}

impl GlassShape {
    /// Resolve continuous corners against the nearest enclosing [GlassCornerScope].
    /// Call in a canvas prepaint or paint callback. With no scope, the minimum
    /// alone sets the radius. This does not inspect native window decorations.
    pub fn concentric(bounds: Bounds<Pixels>, minimum: Pixels, window: &Window) -> Self {
        resolve(GlassContainerShape::current(window), bounds, minimum)
    }

    /// Fit a lens to this element's frame and its nearest [GlassCornerScope].
    pub fn concentric_glass(material: GlassMaterial, minimum: Pixels) -> Canvas<()> {
        canvas(
            |_, _, _| (),
            move |bounds, _, w, cx| {
                Self::concentric(bounds, minimum, w).paint_glass(
                    bounds,
                    material,
                    w,
                    crate::GlassCalibration::for_window(w, cx),
                );
            },
        )
        .size_full()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use gpui::{point, size};
    fn square(x: f32, side: f32) -> Bounds<Pixels> {
        Bounds::new(point(px(x), px(x)), size(px(side), px(side)))
    }
    fn scoped(radius: f32) -> GlassContainerShape {
        GlassContainerShape::new(
            GlassGeometry {
                frame: square(0., 160.),
                scale_factor: 2.,
            },
            px(radius),
        )
    }
    fn child(id: u64) -> GlassShape {
        resolve(nearest(id.into()), square(8., 144.), px(4.))
    }
    fn expected(r: f32) -> GlassShape {
        GlassShape::ContinuousRoundedRectangle([px(r); 4])
    }
    #[test]
    fn nearest_host_only_and_fallback_after_detach() {
        assert_eq!(child(1), expected(4.));
        {
            let _outer = enter(1.into(), scoped(38.));
            assert_eq!(child(1), expected(30.));
            assert_eq!(child(2), expected(4.));
            {
                let _inner = enter(1.into(), scoped(16.));
                assert_eq!(child(1), expected(8.));
            }
            assert_eq!(child(1), expected(30.));
        }
        assert_eq!(child(1), expected(4.));
        assert_eq!(resolve(None, square(0., 6.), px(12.)), expected(3.));
        assert_eq!(resolve(None, square(0., 6.), px(-1.)), expected(0.));
    }
    #[test]
    fn unwind_and_window_switch_restore_parent() {
        let _outer = enter(1.into(), scoped(38.));
        let caught = std::panic::catch_unwind(|| {
            let _inner = enter(2.into(), scoped(24.));
            assert_eq!(child(2), expected(16.));
            panic!("leave child before painting");
        });
        assert!(caught.is_err());
        assert_eq!(child(1), expected(30.));
    }
}
