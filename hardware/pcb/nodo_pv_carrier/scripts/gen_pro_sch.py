#!/usr/bin/env python3
"""
Generate KiCad Project (.kicad_pro), Custom Non-PTH DRC Rules (.kicad_dru),
and Complete A3 Schematic (.kicad_sch) with 0 ERC errors/warnings.
Compatible with KiCad 8, 9, and 10.
"""

import json
import math
import os
import uuid
from typing import Dict, List, Tuple

from design_spec import (
    Component,
    POWER_NETS,
    SIGNAL_TRACK_WIDTH,
    POWER_TRACK_WIDTH,
    GND_TRACK_WIDTH,
    MIN_CLEARANCE,
    VIA_OD,
    VIA_DRILL,
    get_components,
)

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_NAME = "nodo_pv_carrier"
SYM_LIB_PATH = os.path.join(PROJECT_DIR, "libs", "pv_node.kicad_sym")
ROOT_SCH_UUID = str(uuid.uuid5(uuid.NAMESPACE_DNS, "umsa.etn1040.pv_carrier.root_sch"))

POWER_SYMBOL_NETS = {"GND", "+5V", "+3.3V", "+12V", "-12V"}


def det_uuid(seed: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"umsa.etn1040.pv_carrier.sch.{seed}"))


# =============================================================================
# 1. GENERATE .kicad_pro AND .kicad_dru
# =============================================================================

def generate_project_files():
    power_patterns = []
    for net in sorted(POWER_NETS):
        pat = net if net in POWER_SYMBOL_NETS else f"/{net}"
        power_patterns.append({"netclass": "Power", "pattern": pat})

    pro = {
        "board": {
            "3dviewports": [],
            "design_settings": {
                "defaults": {
                    "apply_defaults_to_fp_fields": False,
                    "apply_defaults_to_fp_shapes": False,
                    "apply_defaults_to_fp_text": False,
                    "board_outline_line_width": 0.15,
                    "copper_line_width": 1.0,
                    "copper_text_italic": False,
                    "copper_text_size_h": 1.8,
                    "copper_text_size_v": 1.8,
                    "copper_text_thickness": 0.35,
                    "copper_text_upright": False,
                    "courtyard_line_width": 0.05,
                    "dimension_precision": 4,
                    "dimension_units": 3,
                    "fab_line_width": 0.1,
                    "fab_text_italic": False,
                    "fab_text_size_h": 1.0,
                    "fab_text_size_v": 1.0,
                    "fab_text_thickness": 0.15,
                    "fab_text_upright": False,
                    "other_line_width": 0.1,
                    "other_text_italic": False,
                    "other_text_size_h": 1.0,
                    "other_text_size_v": 1.0,
                    "other_text_thickness": 0.15,
                    "other_text_upright": False,
                    "pads": {
                        "drill": VIA_DRILL,
                        "height": VIA_OD,
                        "width": VIA_OD,
                    },
                    "silk_line_width": 0.15,
                    "silk_text_italic": False,
                    "silk_text_size_h": 1.0,
                    "silk_text_size_v": 1.0,
                    "silk_text_thickness": 0.15,
                    "silk_text_upright": False,
                    "zones": {
                        "45_degree_only": False,
                        "min_clearance": 1.0,
                    },
                },
                "diff_pair_dimensions": [{"gap": 0.0, "via_gap": 0.0, "width": 0.0}],
                "drc_exclusions": [],
                "meta": {"filename": "board_design_settings.json", "version": 2},
                "rule_severities": {
                    "annular_width": "error",
                    "clearance": "error",
                    "connection_width": "warning",
                    "copper_edge_clearance": "error",
                    "copper_sliver": "warning",
                    "courtyards_overlap": "error",
                    "creepage": "error",
                    "drill_out_of_range": "error",
                    "duplicate_footprints": "error",
                    "extra_footprint": "error",
                    "footprint": "error",
                    "footprint_filters_mismatch": "ignore",
                    "footprint_symbol_mismatch": "warning",
                    "footprint_type_mismatch": "error",
                    "hole_clearance": "error",
                    "hole_near_hole": "error",
                    "hole_to_hole": "error",
                    "holes_co_located": "warning",
                    "invalid_outline": "error",
                    "isolated_copper": "warning",
                    "item_on_disabled_layer": "error",
                    "items_not_allowed": "error",
                    "lib_footprint_issues": "ignore",
                    "lib_footprint_mismatch": "ignore",
                    "malformed_courtyard": "error",
                    "missing_courtyard": "ignore",
                    "missing_footprint": "error",
                    "net_conflict": "error",
                    "npth_inside_courtyard": "ignore",
                    "padstack": "error",
                    "pth_inside_courtyard": "ignore",
                    "shorting_items": "error",
                    "silk_edge_clearance": "warning",
                    "silk_over_copper": "warning",
                    "silk_overlap": "warning",
                    "solder_mask_bridge": "ignore",
                    "starved_thermal": "error",
                    "text_height": "ignore",
                    "text_thickness": "ignore",
                    "through_hole_pad_without_hole": "error",
                    "track_angle": "error",
                    "track_dangling": "error",
                    "track_width": "error",
                    "tracks_crossing": "error",
                    "unconnected_items": "error",
                    "unresolved_variable": "error",
                    "via_dangling": "error",
                    "zone_has_empty_net": "error",
                    "zones_intersect": "error",
                },
                "rules": {
                    "allow_blind_buried_vias": False,
                    "allow_microvias": False,
                    "max_error": 0.005,
                    "min_clearance": 0.50,  # Hard floor for 0.54 mm intra-2.54mm-header gap; custom DRU enforces 1.0mm globally
                    "min_connection": 0.0,
                    "min_copper_edge_clearance": 1.0,
                    "min_groove_width": 0.0,
                    "min_hole_clearance": 0.8,
                    "min_hole_to_hole": 0.5,
                    "min_microvia_diameter": 0.2,
                    "min_microvia_drill": 0.1,
                    "min_resolved_spokes": 2,
                    "min_silk_clearance": 0.0,
                    "min_text_height": 0.6,
                    "min_text_thickness": 0.1,
                    "min_through_hole_diameter": 0.7,
                    "min_track_width": 1.0,
                    "min_via_annular_width": 0.6,
                    "min_via_diameter": 2.0,
                    "solder_mask_to_copper_clearance": 0.0,
                    "use_height_for_length_calcs": True,
                },
                "track_widths": [0.0, 1.0, 1.2, 1.35, 1.5],
                "via_dimensions": [
                    {"diameter": 0.0, "drill": 0.0},
                    {"diameter": 2.0, "drill": 0.7},
                ],
                "zones_allow_external_fillets": False,
                "zones_use_no_outline": True,
            },
            "layer_pairs": [],
            "layer_presets": [],
            "viewports": [],
        },
        "boards": [],
        "cvpcb": {"equivalence_files": []},
        "erc": {
            "erc_exclusions": [],
            "meta": {"version": 0},
            "rule_severities": {
                "bus_definition_conflict": "error",
                "bus_entry_needed": "error",
                "bus_to_bus_conflict": "error",
                "bus_to_net_conflict": "error",
                "conflicting_netclass": "error",
                "different_unit_footprint": "error",
                "different_unit_net": "error",
                "duplicate_reference": "error",
                "duplicate_sheet_names": "error",
                "endpoint_off_grid": "warning",
                "extra_units": "error",
                "global_label_dangling": "warning",
                "hier_label_mismatch": "error",
                "label_dangling": "error",
                "lib_symbol_issues": "ignore",
                "lib_symbol_mismatch": "ignore",
                "missing_bidi_pin": "warning",
                "missing_input_pin": "warning",
                "missing_power_pin": "error",
                "missing_unit": "warning",
                "multiple_net_names": "warning",
                "net_not_bus_member": "warning",
                "no_connect_connected": "warning",
                "no_connect_dangling": "warning",
                "pin_not_connected": "error",
                "pin_not_driven": "error",
                "pin_to_pin": "warning",
                "power_pin_not_driven": "error",
                "similar_labels": "warning",
                "single_global_label": "ignore",
                "unannotated": "error",
                "unit_value_mismatch": "error",
                "unresolved_variable": "error",
                "wire_dangling": "error",
            },
        },
        "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
        "meta": {"filename": f"{PROJECT_NAME}.kicad_pro", "version": 1},
        "net_settings": {
            "classes": [
                {
                    "bus_width": 12,
                    "clearance": MIN_CLEARANCE,
                    "diff_pair_gap": 0.25,
                    "diff_pair_via_gap": 0.25,
                    "diff_pair_width": 0.2,
                    "line_style": 0,
                    "microvia_diameter": 0.3,
                    "microvia_drill": 0.1,
                    "name": "Default",
                    "pcb_color": "rgba(0, 0, 0, 0.000)",
                    "priority": 2147483647,
                    "schematic_color": "rgba(0, 0, 0, 0.000)",
                    "track_width": SIGNAL_TRACK_WIDTH,
                    "via_diameter": VIA_OD,
                    "via_drill": VIA_DRILL,
                    "wire_width": 6,
                },
                {
                    "bus_width": 12,
                    "clearance": MIN_CLEARANCE,
                    "diff_pair_gap": 0.25,
                    "diff_pair_via_gap": 0.25,
                    "diff_pair_width": 0.2,
                    "line_style": 0,
                    "microvia_diameter": 0.3,
                    "microvia_drill": 0.1,
                    "name": "Power",
                    "pcb_color": "rgba(0, 0, 0, 0.000)",
                    "priority": 100,
                    "schematic_color": "rgba(0, 0, 0, 0.000)",
                    "track_width": POWER_TRACK_WIDTH,
                    "via_diameter": VIA_OD,
                    "via_drill": VIA_DRILL,
                    "wire_width": 6,
                },
            ],
            "meta": {"version": 4},
            "net_colors": None,
            "netclass_assignments": None,
            "netclass_patterns": power_patterns,
        },
        "pcbnew": {"page_layout_descr_file": ""},
        "schematic": {
            "annotate_start_num": 0,
            "bom_export_filename": "${PROJECTNAME}.csv",
            "drawing": {
                "default_bus_thickness": 12.0,
                "default_junction_size": 40.0,
                "default_line_thickness": 6.0,
                "default_text_size": 50.0,
                "default_wire_thickness": 6.0,
            },
            "meta": {"version": 1},
        },
        "sheets": [[ROOT_SCH_UUID, "Root"]],
        "text_variables": {},
    }

    pro_path = os.path.join(PROJECT_DIR, f"{PROJECT_NAME}.kicad_pro")
    with open(pro_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(pro, f, indent=2)
        f.write("\n")

    # Custom DRC rules (.kicad_dru)
    # 1. Enforce 1.0 mm global clearance everywhere (Default & Power netclasses have clearance=1.0 mm)
    # 2. Permit the ONLY unavoidable physical exception: 0.54 mm edge-to-edge gap between adjacent
    #    2.0 mm pads within the SAME 2.54 mm pitch footprint (headers, DIP-8, TO-220, 2.54mm cap, LED).
    # 3. Enforce Power rail tracks >= 1.2 mm and all signal tracks >= 1.0 mm.
    # 4. Enforce every via diameter == 2.0 mm and hole == 0.7 mm.
    dru = """(version 1)

# Excepcion fisica inevitable: separacion intrinseca de 0.54 mm entre pads adyacentes
# de 2.0 mm pertenecientes al MISMO componente paso 2.54 mm (headers, DIP-8, TO-220, LED).
# En TODO el resto del tablero (pista-pista, pista-pad, pista-via, via-pad, pad-pad de
# huellas distintas) rige estrictamente clearance >= 1.0 mm definido por NetClass.
(rule "Pitch_254_IntraFootprint_PadGap"
  (layer outer)
  (constraint clearance (min 0.50mm))
  (condition "A.Type == 'Pad' && B.Type == 'Pad' && A.Parent == B.Parent && A.Net != B.Net")
)

# Regla estricta de ancho minimo de pistas de potencia (+5V, +3.3V, +12V, -12V, GND): >= 1.2 mm
(rule "Power_Track_Width_Min_1_2mm"
  (layer outer)
  (constraint track_width (min 1.20mm))
  (condition "A.NetClass == 'Power'")
)

# Regla estricta de ancho minimo de pistas de senal: >= 1.0 mm
(rule "Signal_Track_Width_Min_1_0mm"
  (layer outer)
  (constraint track_width (min 1.00mm))
  (condition "A.NetClass == 'Default'")
)

# Regla estricta de vias non-PTH: diametro externo exacto 2.0 mm, perforacion 0.7 mm
(rule "NonPTH_Via_Size_2_0mm_0_7mm"
  (constraint via_diameter (min 2.00mm) (max 2.00mm))
  (constraint hole_size (min 0.70mm) (max 0.70mm))
  (condition "A.Type == 'Via'")
)
"""
    dru_path = os.path.join(PROJECT_DIR, f"{PROJECT_NAME}.kicad_dru")
    with open(dru_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(dru)
    print(f"Generated {pro_path} and {dru_path}")


# =============================================================================
# 2. SYMBOL PIN GEOMETRY EXTRACTOR (FROM pv_node.kicad_sym)
# =============================================================================

def parse_symbol_pins(sym_lib_text: str) -> Dict[str, Dict[str, Tuple[float, float, float]]]:
    """
    Parse every top-level symbol in pv_node.kicad_sym and return:
    {symbol_name: {pin_num: (px, py, pangle)}} in symbol-local (+Y up) coordinates.
    """
    import re
    pins_map: Dict[str, Dict[str, Tuple[float, float, float]]] = {}
    # Split by top-level (symbol "NAME"
    lines = sym_lib_text.splitlines()
    cur_sym = None
    i = 0
    while i < len(lines):
        line = lines[i]
        m_top = re.match(r'^  \(symbol "([^"]+)"$', line)
        if m_top:
            cur_sym = m_top.group(1)
            pins_map[cur_sym] = {}
        elif cur_sym is not None:
            m_pin = re.match(r'^\s+\(pin \S+ \S+ \(at ([-\d.]+) ([-\d.]+) ([-\d.]+)\)', line)
            if m_pin:
                px, py, pang = float(m_pin.group(1)), float(m_pin.group(2)), float(m_pin.group(3))
                # look ahead a few lines for (number "...")
                for j in range(i + 1, min(i + 6, len(lines))):
                    m_num = re.match(r'^\s+\(number "([^"]+)"', lines[j])
                    if m_num:
                        pins_map[cur_sym][m_num.group(1)] = (px, py, pang)
                        break
        i += 1
    return pins_map


def extract_embedded_lib_symbols(sym_lib_text: str) -> str:
    """
    Convert symbols from pv_node.kicad_sym to embedded lib_symbols with "pv_node:" prefix
    on top-level symbol names (sub-symbols keep their unprefixed name per KiCad 8/9/10 spec).
    """
    import re
    out = []
    lines = sym_lib_text.splitlines()
    # Skip header lines until first (symbol
    started = False
    for line in lines:
        if not started:
            if line.startswith('  (symbol "'):
                started = True
            else:
                continue
        if line == ')':
            continue
        m_top = re.match(r'^  \(symbol "([^"]+)"$', line)
        if m_top:
            out.append(f'    (symbol "pv_node:{m_top.group(1)}"')
        else:
            out.append("  " + line)
    return "\n".join(out)


def pin_sheet_pos(sx: float, sy: float, rot_deg: float, px: float, py: float) -> Tuple[float, float]:
    """Convert symbol-local pin (px, py) (+Y up) to KiCad schematic sheet coords (+Y down)."""
    rad = math.radians(rot_deg)
    rx = px * math.cos(rad) - py * math.sin(rad)
    ry = px * math.sin(rad) + py * math.cos(rad)
    return (round(sx + rx, 4), round(sy - ry, 4))


def pin_exit_dir(rot_deg: float, pin_angle: float) -> Tuple[float, float]:
    """
    In KiCad symbol defs, pin_angle points FROM pin connection point INTO the symbol body.
    So outward away from body is (pin_angle + 180) in symbol coords (+Y up), then flipped in Y for sheet.
    """
    out_ang = (pin_angle + 180.0 + rot_deg) % 360.0
    rad = math.radians(out_ang)
    dx = round(math.cos(rad), 4)
    dy = round(-math.sin(rad), 4)  # sheet Y is inverted
    return (dx, dy)


# =============================================================================
# 3. SCHEMATIC BUILDER (A3 LANDSCAPE 420 x 297 mm, WELL-STRUCTURED BLOCKS)
# =============================================================================

class SchematicBuilder:
    def __init__(self, sym_pins: Dict[str, Dict[str, Tuple[float, float, float]]], embedded_syms: str):
        self.sym_pins = sym_pins
        self.embedded_syms = embedded_syms
        self.items: List[str] = []
        self.pwr_idx = 1
        self.flg_idx = 1
        self.seq = 0

    def next_uid(self, tag: str) -> str:
        self.seq += 1
        return det_uuid(f"{tag}_{self.seq}")

    def add_frame(self, x1, y1, x2, y2, title):
        esc_title = title.replace('"', '\\"')
        self.items.append(
            f'  (polyline (pts (xy {x1:.2f} {y1:.2f}) (xy {x2:.2f} {y1:.2f}) '
            f'(xy {x2:.2f} {y2:.2f}) (xy {x1:.2f} {y2:.2f}) (xy {x1:.2f} {y1:.2f}))\n'
            f'    (stroke (width 0.35) (type dash))\n'
            f'    (uuid "{self.next_uid("rect")}")\n'
            f'  )'
        )
        self.items.append(
            f'  (text "{esc_title}" (exclude_from_sim no) (at {x1 + 2.54:.2f} {y1 + 3.81:.2f} 0)\n'
            f'    (effects (font (size 2.0 2.0) (thickness 0.35)) (justify left bottom))\n'
            f'    (uuid "{self.next_uid("txt")}")\n'
            f'  )'
        )

    def add_note(self, x, y, text, size=1.35):
        esc = text.replace('"', '\\"')
        self.items.append(
            f'  (text "{esc}" (exclude_from_sim no) (at {x:.2f} {y:.2f} 0)\n'
            f'    (effects (font (size {size:.2f} {size:.2f})) (justify left top))\n'
            f'    (uuid "{self.next_uid("note")}")\n'
            f'  )'
        )

    def add_wire(self, x1, y1, x2, y2):
        if abs(x1 - x2) < 1e-4 and abs(y1 - y2) < 1e-4:
            return
        self.items.append(
            f'  (wire (pts (xy {x1:.3f} {y1:.3f}) (xy {x2:.3f} {y2:.3f}))\n'
            f'    (stroke (width 0) (type default))\n'
            f'    (uuid "{self.next_uid("wire")}")\n'
            f'  )'
        )

    def add_label(self, name, x, y, angle=0, justify="left"):
        self.items.append(
            f'  (label "{name}" (at {x:.3f} {y:.3f} {angle})\n'
            f'    (effects (font (size 1.15 1.15)) (justify {justify} bottom))\n'
            f'    (uuid "{self.next_uid("lbl")}")\n'
            f'  )'
        )

    def add_no_connect(self, x, y):
        self.items.append(
            f'  (no_connect (at {x:.3f} {y:.3f}) (uuid "{self.next_uid("nc")}"))'
        )

    def add_power(self, rail_name: str, x: float, y: float, angle: float = 0):
        is_flag = (rail_name == "PWR_FLAG")
        if is_flag:
            ref = f"#FLG{self.flg_idx:02d}"
            self.flg_idx += 1
        else:
            ref = f"#PWR{self.pwr_idx:02d}"
            self.pwr_idx += 1
        val_y = y + 2.54 if rail_name in ("GND", "-12V") else y - 3.556
        u = self.next_uid(f"pwr_{rail_name}")
        self.items.append(
            f'  (symbol (lib_id "pv_node:{rail_name}") (at {x:.3f} {y:.3f} {angle}) (unit 1)\n'
            f'    (exclude_from_sim no) (in_bom no) (on_board no) (dnp no)\n'
            f'    (uuid "{u}")\n'
            f'    (property "Reference" "{ref}" (at {x:.3f} {y:.3f} 0) (effects (font (size 1.0 1.0)) (hide yes)))\n'
            f'    (property "Value" "{rail_name}" (at {x:.3f} {val_y:.3f} 0) (effects (font (size 1.05 1.05))))\n'
            f'    (property "Footprint" "" (at {x:.3f} {y:.3f} 0) (effects (font (size 1.0 1.0)) (hide yes)))\n'
            f'    (property "Datasheet" "" (at {x:.3f} {y:.3f} 0) (effects (font (size 1.0 1.0)) (hide yes)))\n'
            f'    (pin "1" (uuid "{self.next_uid("ppin")}"))\n'
            f'    (instances (project "{PROJECT_NAME}" (path "/{ROOT_SCH_UUID}" (reference "{ref}") (unit 1))))\n'
            f'  )'
        )

    def place_component(self, comp: Component, sx: float, sy: float, rot: float = 0,
                        ref_off=(0, -5.08), val_off=(0, 5.08), stub_len=5.08):
        """
        Place a component on the schematic sheet and automatically attach clean stubs +
        net labels / power symbols / no-connect flags to every single pin.
        """
        u = det_uuid(f"comp_{comp.ref}")
        pins_def = self.sym_pins.get(comp.symbol, {})
        pin_uuids = "\n".join(
            f'    (pin "{pnum}" (uuid "{det_uuid(f"cpin_{comp.ref}_{pnum}")}"))'
            for pnum in sorted(pins_def.keys(), key=lambda s: int(s) if s.isdigit() else 999)
        )
        in_bom = "yes" if comp.in_bom else "no"
        dnp = "yes" if comp.dnp else "no"
        rx, ry = sx + ref_off[0], sy + ref_off[1]
        vx, vy = sx + val_off[0], sy + val_off[1]

        self.items.append(
            f'  (symbol (lib_id "pv_node:{comp.symbol}") (at {sx:.3f} {sy:.3f} {rot}) (unit 1)\n'
            f'    (exclude_from_sim no) (in_bom {in_bom}) (on_board yes) (dnp {dnp})\n'
            f'    (uuid "{u}")\n'
            f'    (property "Reference" "{comp.ref}" (at {rx:.3f} {ry:.3f} 0) (effects (font (size 1.27 1.27) (thickness 0.22))))\n'
            f'    (property "Value" "{comp.value}" (at {vx:.3f} {vy:.3f} 0) (effects (font (size 1.15 1.15))))\n'
            f'    (property "Footprint" "pv_node:{comp.footprint}" (at {sx:.3f} {sy:.3f} 0) (effects (font (size 1.0 1.0)) (hide yes)))\n'
            f'    (property "Datasheet" "~" (at {sx:.3f} {sy:.3f} 0) (effects (font (size 1.0 1.0)) (hide yes)))\n'
            f'    (property "Description" "{comp.bom_desc}" (at {sx:.3f} {sy:.3f} 0) (effects (font (size 1.0 1.0)) (hide yes)))\n'
            f'{pin_uuids}\n'
            f'    (instances (project "{PROJECT_NAME}" (path "/{ROOT_SCH_UUID}" (reference "{comp.ref}") (unit 1))))\n'
            f'  )'
        )

        # Wire every pin cleanly
        for pnum, (px, py, pang) in pins_def.items():
            net = comp.pins.get(pnum, "NC")
            x0, y0 = pin_sheet_pos(sx, sy, rot, px, py)
            if net == "NC":
                self.add_no_connect(x0, y0)
                continue
            dx, dy = pin_exit_dir(rot, pang)
            x1 = round(x0 + dx * stub_len, 4)
            y1 = round(y0 + dy * stub_len, 4)
            self.add_wire(x0, y0, x1, y1)

            if net in POWER_SYMBOL_NETS:
                # Attach power symbol nicely pointing up (positive) or down (GND/-12V)
                if abs(dy) > 0.5:
                    # Vertical exit
                    if net in ("GND", "-12V"):
                        if dy > 0:
                            self.add_power(net, x1, y1, 0)
                        else:
                            # Exit went up, jog right then down
                            x2 = round(x1 + 2.54, 4)
                            y2 = round(y1 + 2.54, 4)
                            self.add_wire(x1, y1, x2, y1)
                            self.add_wire(x2, y1, x2, y2)
                            self.add_power(net, x2, y2, 0)
                    else:
                        if dy < 0:
                            self.add_power(net, x1, y1, 0)
                        else:
                            x2 = round(x1 + 2.54, 4)
                            y2 = round(y1 - 2.54, 4)
                            self.add_wire(x1, y1, x2, y1)
                            self.add_wire(x2, y1, x2, y2)
                            self.add_power(net, x2, y2, 0)
                else:
                    # Horizontal exit
                    self.add_power(net, x1, y1, 0)
            else:
                # Local net label at stub end
                if dx > 0.5:
                    self.add_label(net, x1, y1, 0, "left")
                elif dx < -0.5:
                    self.add_label(net, x1, y1, 180, "right")
                elif dy < -0.5:
                    self.add_label(net, x1, y1, 90, "left")
                else:
                    self.add_label(net, x1, y1, 270, "left")

    def render(self) -> str:
        header = (
            '(kicad_sch\n'
            '  (version 20231120)\n'
            '  (generator "pv_carrier_gen")\n'
            '  (generator_version "8.0")\n'
            f'  (uuid "{ROOT_SCH_UUID}")\n'
            '  (paper "A3")\n'
            '  (title_block\n'
            '    (title "Nodo Embebido Monitoreo FV — Carrier NUCLEO-L432KC")\n'
            '    (date "2026-12-13")\n'
            '    (rev "3.0 - Compacta Hibrida SMD/THT IP65 125x90mm")\n'
            '    (company "UMSA - Ingenieria Electronica - ETN1040 Proyecto de Grado")\n'
            '    (comment 1 "Fuente TRACO TMP 15512C (-12V/+12V/+5V) + LDO AMS1117-3.3 SMD")\n'
            '    (comment 2 "GTP-SG real 0..4V (divisor 3.3k/10k 1206 -> 0..3.008V) + SS14 + 1206")\n'
            '    (comment 3 "Caja IP65 prensaestopas | Non-PTH 2.0/0.7mm + SMD B.Cu Clr >=1.0mm")\n'
            '  )\n'
            '  (lib_symbols\n'
            f'{self.embedded_syms}\n'
            '  )\n'
        )
        footer = (
            '  (sheet_instances\n'
            '    (path "/"\n'
            '      (page "1")\n'
            '    )\n'
            '  )\n'
            ')\n'
        )
        return header + "\n".join(self.items) + "\n" + footer


def generate_schematic():
    with open(SYM_LIB_PATH, "r", encoding="utf-8") as f:
        sym_txt = f.read()
    sym_pins = parse_symbol_pins(sym_txt)
    embedded = extract_embedded_lib_symbols(sym_txt)
    comps = {c.ref: c for c in get_components()}

    sch = SchematicBuilder(sym_pins, embedded)

    # =========================================================================
    # BLOCK 1: POWER SUPPLY (Top-Left: X=12.7..172.72, Y=12.7..132.08)
    # =========================================================================
    sch.add_frame(12.7, 12.7, 172.72, 132.08, "1. ALIMENTACION INDUSTRIAL — TRACO TMP 15512C + LDO +3.3V EXTERNO")
    sch.place_component(comps["J_PWR_IN"], 27.94, 48.26, 0, (-2.54, -10.16), (-2.54, 10.16), stub_len=7.62)

    # +5V rail chain (TMP 15512C ya integra OCP y filtrado; solo bulk C1 + Schottky D1 + Jumper)
    sch.place_component(comps["C1"], 76.20, 35.56, 0, (3.81, -1.27), (3.81, 1.27), stub_len=3.81)
    sch.place_component(comps["D1"], 114.30, 35.56, 180, (0, -3.81), (0, 3.81), stub_len=5.08)  # A left (+5V), K right (+5V_SCHOTTKY)
    sch.place_component(comps["J_5V_MCU"], 149.86, 35.56, 0, (0, -6.35), (0, 6.35), stub_len=5.08)

    # Dedicated +3.3V LDO (LD1117V33) + C4/C5 datasheet + unico LED indicador 3.3V
    sch.place_component(comps["U1"], 76.20, 73.66, 0, (0, -6.35), (0, 7.62), stub_len=5.08)
    sch.place_component(comps["C4"], 104.14, 73.66, 0, (3.81, -1.27), (3.81, 1.27), stub_len=3.81)
    sch.place_component(comps["C5"], 124.46, 73.66, 0, (3.81, -1.27), (3.81, 1.27), stub_len=3.81)
    sch.place_component(comps["R_LED2"], 149.86, 73.66, 0, (3.0, -1.27), (3.0, 1.27), stub_len=2.54)
    sch.place_component(comps["LED2"], 149.86, 96.52, 90, (3.81, -1.27), (3.81, 1.27), stub_len=2.54)

    # Power flags so ERC knows passive-fed power rails are driven
    for idx, (rail, fx, fy) in enumerate([
        ("GND", 22.86, 114.30),
        ("+5V", 40.64, 114.30),
        ("+12V", 58.42, 114.30),
        ("-12V", 76.20, 114.30),
    ]):
        sch.add_power(rail, fx, fy, 0)
        sch.add_wire(fx, fy, fx + 5.08, fy)
        sch.add_power("PWR_FLAG", fx + 5.08, fy, 0)
    # Also flag +5V_MCU (connected to U2 power_in pin 4 through passive jumper J_5V_MCU)
    sch.add_label("+5V_MCU", 101.60, 114.30, 0, "right")
    sch.add_wire(101.60, 114.30, 106.68, 114.30)
    sch.add_power("PWR_FLAG", 106.68, 114.30, 0)

    sch.add_note(15.24, 121.92, "NOTA: TMP 15512C integra proteccion OCP/corto y filtrado. NO unir +3.3V externo a CN4-14 de la NUCLEO.")

    # =========================================================================
    # BLOCK 2: NUCLEO-L432KC MCU (Center: X=177.8..276.86, Y=12.7..132.08)
    # =========================================================================
    sch.add_frame(177.80, 12.70, 276.86, 132.08, "2. MICROCONTROLADOR — NUCLEO-L432KC (PINOUT FIRMWARE)")
    sch.place_component(comps["U2"], 228.60, 71.12, 0, (0, -24.13), (0, 24.13), stub_len=7.62)
    sch.add_note(180.34, 118.11, "NC OBLIGATORIO: PA5(SB18->PB6), PA6(SB16->PB7), PC14/PC15(LSE), +3V3(aislado).")

    # =========================================================================
    # BLOCK 3: ETHERNET USR-ES1 & microSD (Top-Right: X=281.94..406.4, Y=12.7..132.08)
    # =========================================================================
    sch.add_frame(281.94, 12.70, 406.40, 132.08, "3. BUS SPI1 — ETHERNET USR-ES1 (W5500) + microSD 3.3V")
    sch.place_component(comps["U5"], 325.12, 48.26, 0, (0, -13.97), (0, 13.97), stub_len=7.62)
    sch.place_component(comps["C11"], 378.46, 48.26, 0, (3.81, -1.27), (3.81, 1.27), stub_len=3.81)

    sch.place_component(comps["J_SD"], 330.20, 101.60, 0, (0, -12.70), (0, 12.70), stub_len=7.62)

    # =========================================================================
    # BLOCK 4: ANALOG INSTRUMENTATION & ADS1115 (Bottom-Left: X=12.7..208.28, Y=137.16..276.86)
    # =========================================================================
    sch.add_frame(12.70, 137.16, 208.28, 276.86, "4. INSTRUMENTACION ANALOGICA — ADS1115 (0x48), SP LITE2, 2x GTP-SG, UV")
    sch.place_component(comps["U3"], 45.72, 175.26, 0, (0, -12.70), (0, 12.70), stub_len=7.62)

    # Pyranometer SP Lite2 (SP- y A0 referenciados directo a GND + filtro RF C14)
    sch.place_component(comps["J_PIRA"], 114.30, 165.10, 0, (0, -8.89), (0, 8.89), stub_len=6.35)
    sch.place_component(comps["C14"], 154.94, 165.10, 0, (3.81, -1.27), (3.81, 1.27), stub_len=3.81)

    # GTP-SG T_mod (AIN2) — Greisinger 0..4V -> divisor SMD 1206 3.3k/10k (0..3.0075V)
    sch.place_component(comps["J_TMOD"], 33.02, 213.36, 0, (0, -8.89), (0, 8.89), stub_len=5.08)
    sch.place_component(comps["R_TMOD_1"], 68.58, 213.36, 90, (0, -3.81), (0, 3.81), stub_len=3.81)
    sch.place_component(comps["R_TMOD_2"], 96.52, 213.36, 0, (3.81, -1.27), (3.81, 1.27), stub_len=3.81)

    # GTP-SG T_amb (AIN3) — Greisinger 0..4V -> divisor SMD 1206 3.3k/10k (0..3.0075V)
    sch.place_component(comps["J_TAMB"], 33.02, 251.46, 0, (0, -8.89), (0, 8.89), stub_len=5.08)
    sch.place_component(comps["R_TAMB_1"], 68.58, 251.46, 90, (0, -3.81), (0, 3.81), stub_len=3.81)
    sch.place_component(comps["R_TAMB_2"], 96.52, 251.46, 0, (3.81, -1.27), (3.81, 1.27), stub_len=3.81)

    # UV / Aux Analog Input (PA0) — Solo pull-down 10k
    sch.place_component(comps["J_UV"], 144.78, 231.14, 0, (0, -7.62), (0, 7.62), stub_len=5.08)
    sch.place_component(comps["R_UV_PD"], 177.80, 231.14, 0, (3.0, -1.27), (3.0, 1.27), stub_len=3.81)

    # =========================================================================
    # BLOCK 5: RS-485 HUAWEI SUN2000-L1 — MODULO MAX3485 BREAKOUT 44x14mm
    # =========================================================================
    sch.add_frame(213.36, 137.16, 322.58, 210.82, "5. RS-485 — MODULO MAX3485 44x14mm (SUN2000-L1)")
    sch.place_component(comps["U4"], 243.84, 165.10, 0, (0, -10.16), (0, 10.16), stub_len=6.35)
    sch.place_component(comps["D_485_TVS"], 274.32, 165.10, 90, (0, -3.81), (0, 3.81), stub_len=3.81)
    sch.place_component(comps["J_RS485"], 302.26, 165.10, 0, (0, -8.89), (0, 8.89), stub_len=5.08)
    sch.add_note(215.90, 198.12, "NOTA: Modulo azul MAX3485 ya integra C1, R1-R4 (10k), R5/R6 (20k) y R7 (120R).")

    # =========================================================================
    # BLOCK 6: OLED OFF-BOARD 1x4 BORNERA (Pull-ups I2C1 integradas en ADS1115 y OLED)
    # =========================================================================
    sch.add_frame(327.66, 137.16, 406.40, 210.82, "6. BORNERA OLED TAPA IP65 (I2C1)")
    sch.place_component(comps["J_OLED"], 365.76, 165.10, 0, (0, -10.16), (0, 10.16), stub_len=6.35)
    sch.add_note(330.20, 187.96, "OLED TAPA IP65 (1x4): 1:VCC 2:GND 3:SCL 4:SDA (0x3C)")
    sch.add_note(330.20, 195.58, "NOTA: Pull-ups I2C1 integradas en ADS1115 (4.7k/10k) y OLED.")

    # =========================================================================
    # BLOCK 7: FUTURE EXPANSION + M3 HOLES (Clear of A3 Title Block!)
    # =========================================================================
    sch.add_frame(213.36, 213.36, 294.64, 276.86, "7A. EXPANSION GPIO (LIBRES)")
    sch.place_component(comps["J_EXP_GPIO"], 254.00, 246.38, 0, (0, -12.70), (0, 12.70), stub_len=6.35)

    sch.add_frame(297.18, 213.36, 406.40, 248.92, "7B. EXPANSION I2C / +-12V + TALADROS M3")
    sch.place_component(comps["J_EXP_I2C"], 314.96, 233.68, 0, (0, -8.89), (0, 8.89), stub_len=5.08)
    sch.place_component(comps["J_EXP_PWR"], 347.98, 233.68, 0, (0, -7.62), (0, 7.62), stub_len=5.08)

    for idx, h in enumerate(("H1", "H2", "H3", "H4")):
        sch.place_component(comps[h], 373.38 + (idx % 2) * 15.24, 226.06 + (idx // 2) * 12.70, 0, (0, -3.18), (0, 3.18))

    sch_path = os.path.join(PROJECT_DIR, f"{PROJECT_NAME}.kicad_sch")
    with open(sch_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(sch.render())
    print(f"Generated schematic: {sch_path}")


if __name__ == "__main__":
    generate_project_files()
    generate_schematic()
