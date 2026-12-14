"""What each graph shows, for the small "i" button in its corner.

One text per graph, shared by the desktop app and the web version (the web gets it through
bridge.catalog). A sentence that is only true on one platform goes in that platform's extra.
"""
from __future__ import annotations

_BACKGROUND = "Background colour: pressure, speed or Mach number, as picked in the Background menu. " \
              "For pressure, blue is suction and red is high pressure."
_MARKS = "Yellow dot: stagnation point, where the flow splits. Green triangle: the flow turns turbulent. " \
         "Red X: the flow separates. Red dashed lines (supersonic only): Mach waves."
_PROBE = "Drag the red probe to measure the speed, Mach number, pressure and Cp along a streamline. " \
         "Right-click to lock it to one streamline. Scroll to zoom."
_CP_AXIS = "The axis is flipped, so suction is at the top. The gap between the curves is what makes the lift."
_CP_LINES = "Thin dashed curves: the same without compressibility. Purple dotted line: the Cp where the flow " \
            "reaches the speed of sound. Both appear only at higher speeds."
_STATION = "Thin red line: the section station you set in the controls."
_RADIUS = "Thin red line: the blade section you set in the controls."
_COMPUTE = "Press the Compute button to draw it."
_ALPHA_NOW = "Red line: the current angle of attack."
_DOTS = "Hover over a dot to read its values; click it to keep them shown."
_HOVER = "Hover over a curve to read its values."


def _info(*lines, desktop=(), web=()):
    return {"desktop": "\n".join([*lines, *desktop]), "web": "\n".join([*lines, *web])}


def _curve(*lines, desktop=(), web=()):
    return _info(*lines, desktop=desktop, web=(*web, _HOVER))


GRAPH_INFO = {
    # ---------------------------------------------------------- flow pictures
    "flow_airfoil": _info("Air flowing from left to right past the airfoil.", _BACKGROUND, _MARKS, _PROBE),
    "flow_wing_section": _info(
        "Air flowing past a slice of the wing, taken at the section station you set in the controls and at the "
        "angle that slice really meets.", _BACKGROUND, _MARKS, _PROBE),
    "flow_blade_section": _info(
        "Air flowing past a slice of the blade, taken at the radius you set in the controls and seen as if you "
        "moved with the blade.", _BACKGROUND, _MARKS, _PROBE),
    "flow_slipstream": _info(
        "Side view of the air drawn through the propeller, from left to right. The thick line is the propeller "
        "disk seen edge-on.",
        "See how the stream speeds up and narrows, and how the pressure jumps at the disk.", _BACKGROUND, _PROBE),
    "flow_blunt": _info(
        "Ideal air flow past the body, from left to right. Ideal flow never separates; the pink area sketches "
        "where the real wake would be.", _BACKGROUND, _PROBE),
    "along_streamline": _curve(
        "How the quantity in the menu above changes along the probe's streamline, from upstream (left) to "
        "downstream (right).",
        "Red dot: the probe. Dotted line: the free-stream value to compare with.",
        desktop=["Drag the red dot to slide the probe along the streamline."]),
    # ---------------------------------------------------------- airfoil
    "cp_airfoil": _curve(
        "Pressure coefficient Cp on the surface, from the nose (x/c = 0) to the tail (x/c = 1). Blue: upper "
        "surface. Orange: lower surface.", _CP_AXIS,
        "Red dot: the surface point you set in the controls.", _CP_LINES),
    "polar_cl": _curve(
        "Lift coefficient CL at each angle of attack α. Dashed: ideal flow without friction.",
        "Read the lift slope, the angle of zero lift, and the stall angle where CL peaks.", _COMPUTE,
        desktop=[_ALPHA_NOW, _DOTS]),
    "polar_cd": _curve(
        "Lift coefficient CL against drag coefficient CD. Each dot is one angle of attack.",
        "Read the lowest drag and how much drag each amount of lift costs.", _COMPUTE, desktop=[_DOTS]),
    "polar_cm": _curve(
        "Pitching moment coefficient Cm about the quarter chord at each angle of attack.",
        "Negative values turn the nose down, positive values turn it up.", _COMPUTE, desktop=[_ALPHA_NOW, _DOTS]),
    "polar_ld": _curve(
        "Lift divided by drag at each angle of attack.",
        "The peak is the most efficient angle.", _COMPUTE, desktop=[_ALPHA_NOW, _DOTS]),
    "bl_theta": _info(
        "Momentum thickness θ of the boundary layer, the thin layer of air slowed by the surface. Blue: upper "
        "surface. Orange: lower surface.",
        "It grows toward the tail; the thicker it ends up, the more drag."),
    "bl_h": _info(
        "Shape factor H, a measure of how close the boundary layer is to separating. Blue: upper surface. "
        "Orange: lower surface.",
        "A sharp drop marks the change from laminar to turbulent flow. After that, reaching the red dotted line "
        "(2.0) means the flow separates."),
    "bl_cf": _info(
        "Skin friction along the surface. Blue: upper surface. Orange: lower surface.",
        "A jump up marks the change to turbulent flow. If it stays at zero, the flow has separated."),
    # ---------------------------------------------------------- wing
    "wing_3d": _info(
        "The wing in 3-D, with the air flowing toward +x. Panel colour: loading ΔCp, the pressure difference "
        "between the two sides. Yellow panels carry the most lift.",
        "Red lines: air swirling around the wing tips (tip vortices).",
        "The title gives the lift, the induced drag and the span efficiency e.",
        "Drag to turn the view, or use the X/Y/Z axes or the View menu.",
        desktop=["Blue lines: air pushed down behind the wing (downwash)."]),
    "span_cl": _curve(
        "Lift coefficient cl of each section, from tip (−1) to tip (+1). Dotted: the whole wing's CL.",
        "The sections with the highest cl tend to stall first. Red crosses: already stalled.", _STATION,
        desktop=[_DOTS]),
    "span_loading": _curve(
        "How much lift each part of the span carries, from tip to tip.",
        "Dashed: the ideal elliptic shape with the same total lift. The closer the match, the lower the induced "
        "drag.", _STATION),
    "span_angles": _curve(
        "Orange: induced angle, how far the downwash tilts the air. Green: effective angle, what each section "
        "really meets. Dotted: the angle you set for the wing root.",
        "Where the green curve is highest, the wing works hardest.", _STATION),
    "span_chord": _curve(
        "Purple, left axis: the chord (width) of the wing along the span.",
        "Gold, right axis: profile drag coefficient cd of each section. Read where drag is highest.", _STATION),
    "cp_wing_section": _curve(
        "Pressure coefficient Cp on the wing slice at the section station, from nose (0) to tail (1). Blue: upper "
        "surface. Orange: lower surface.", _CP_AXIS, web=[_CP_LINES]),
    "lift_curve": _curve(
        "Lift coefficient of the whole wing at each angle of attack. Dashed: the airfoil alone in 2-D.",
        "Read the lift slope and the stall. A real wing has a gentler slope because its tip vortices tilt the "
        "air.", _COMPUTE, desktop=[_DOTS]),
    "wing_polar": _curve(
        "Lift coefficient against drag coefficient for the whole wing. Dots: total drag. Dashed: induced drag only.",
        "The gap between the curves is the friction, pressure and wave drag.", _COMPUTE, desktop=[_DOTS]),
    "wing_ld": _curve(
        "Lift divided by drag for the whole wing at each angle of attack.",
        "The peak is the most efficient angle.", _COMPUTE, desktop=[_DOTS]),
    # ---------------------------------------------------------- propeller
    "prop_thrust": _curve(
        "Thrust made by each ring of the propeller, from hub to tip (r/R = 1).",
        "The peak is the part of the blade that pulls hardest.", _RADIUS),
    "prop_torque": _curve(
        "Torque needed to turn each ring of the propeller, from hub to tip (r/R = 1).",
        "The peak is the part that takes the most engine effort.", _RADIUS),
    "prop_angles": _curve(
        "Angles along the blade. Dashed: blade angle β (how the blade is set). Inflow angle φ: the direction the "
        "air comes from. Angle of attack α is the difference between them.",
        "Read where α is too high (near stall) or close to zero (little thrust).", _RADIUS),
    "prop_mach": _curve(
        "Mach number of the air each part of the blade meets, from hub to tip.",
        "Where the curve passes the red dotted line (0.85), drag and noise rise quickly.", _RADIUS),
    "cp_blade_section": _curve(
        "Pressure coefficient Cp on the blade slice, from nose (0) to tail (1). Blue: suction (upper) side. "
        "Orange: pressure (lower) side.", _CP_AXIS, web=[_CP_LINES]),
    "map_ct": _curve(
        "Thrust coefficient CT against advance ratio J, which is how many diameters the aircraft moves forward per "
        "turn.", "Below zero the propeller no longer pulls.", _COMPUTE,
        desktop=["Red line: the current operating point.", _DOTS]),
    "map_cp": _curve(
        "Power coefficient CP against advance ratio J.",
        "Read how much shaft power the propeller needs at each flight condition.", _COMPUTE,
        desktop=["Red line: the current operating point.", _DOTS]),
    "map_eta": _curve(
        "Efficiency η against advance ratio J: the share of the shaft power that becomes useful thrust power.",
        "The peak is the best flight condition for this propeller.", _COMPUTE,
        desktop=["Red line: the current operating point.", _DOTS]),
    "prop_3d": _info(
        "The propeller in 3-D, built from the airfoil, chord and pitch in the controls. Black ring: the hub. Dotted "
        "ring: the circle swept by the tips. It flies toward −x.",
        "Use it to check the blade shape and twist.",
        "Drag to turn the view, or use the X/Y/Z axes or the View menu."),
    # ---------------------------------------------------------- blunt bodies
    "cp_blunt": _curve(
        "Pressure coefficient Cp around the body, by angle from the front (0°). The axis is flipped, so suction is "
        "at the top. Blue: ideal flow.",
        "For a cylinder without spin, the dashed curve is a typical measurement: the low pressure it keeps at the "
        "back is what causes the drag.",
        "Red lines: where a laminar boundary layer would separate."),
    "drag_reynolds": _curve(
        "Drag coefficient CD against Reynolds number (size × speed), on log scales, for a cylinder and a sphere.",
        "Red dot: your body now. The sudden dip near 3×10⁵ is the drag crisis: the boundary layer turns turbulent "
        "and the wake shrinks.", desktop=[_DOTS]),
    # ---------------------------------------------------------- airfoil library
    "airfoil_shape": _info(
        "The airfoil's outline drawn to scale, from the nose (0) to the tail (1) in chord lengths.",
        "Compare thickness, camber (curvature) and nose shape before you choose."),
}
