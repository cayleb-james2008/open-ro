//! OpenRO UI Kit Pipeline (Gap #80, Gap #91):
//! - 10 Dissected AAA UI Craft Rules (incl. #8 image-gen panel coverage, #9 dense master-detail taste)
//! - 4 Mixable Layout Topologies (`skybridge-crest`, `perimeter-command`, `workshop-ribbon`, `compact-mobile-split`)
//! - 5 Original Visual Skins (`obsidian`, `daylight`, `crimson`, `steel`, `minimal`)
//! - 7 Cohesive UI Asset Sheet Recipes (`chrome_sheet`, `icons_sheet`, `cartoon_icons_sheet`, `rarity_frames_sheet`, `card_borders_sheet`, `panels_sheet`, `anime_faces_sheet`)
//! - Single-line `character_art = false` ChatGPT Image Gen prompts + deterministic 2x Pillow `procedural_fallback`
//! - Auto-slicer integration (`image_ops::slice_ui_sheet`) -> `art/ui/<skin>/*.png` + `art/ui/slices.json`

use crate::assets::{append_art_log, art_generate};
use crate::gui_designer::{save_project_screen, ui_kit_screen_doc};
use crate::image_ops::{render_procedural_ui_sheet, slice_ui_sheet, update_slices_json};
use crate::opencloud::{now_iso, safe_rel, sha256_hex, Oc};
use crate::secrets::SecretStore;
use crate::tool_adapters::{maybe_invoke_override, InvokeCtx};
use serde_json::{json, Value};
use std::path::Path;

#[derive(Clone, Debug)]
pub struct UiCraftRule {
    pub id: &'static str,
    pub number: u8,
    pub title: &'static str,
    pub rule: &'static str,
    pub roblox_binding: &'static str,
    pub anti_pattern: &'static str,
}

#[derive(Clone, Debug)]
pub struct LayoutTopologySpec {
    pub id: &'static str,
    pub name: &'static str,
    pub summary: &'static str,
    pub anchor_zones: &'static [&'static str],
    pub mobile_safe: bool,
}

#[derive(Clone, Debug)]
pub struct LayoutTwistSpec {
    pub id: &'static str,
    pub name: &'static str,
    pub summary: &'static str,
    pub hud_anchor: &'static str,
    pub anchor_zones: &'static [&'static str],
    pub settings_placement: &'static str,
    pub mobile_safe: bool,
}

#[derive(Clone, Debug)]
pub struct SkinTokens {
    pub bg: &'static str,
    pub surface: &'static str,
    pub surface_elevated: &'static str,
    pub text: &'static str,
    pub text_muted: &'static str,
    pub accent: &'static str,
    pub accent_fg: &'static str,
    pub rim: &'static str,
    pub stroke_dark: &'static str,
    pub danger: &'static str,
    pub danger_fg: &'static str,
    pub crest_fill: &'static str,
    pub crest_trim: &'static str,
}

impl SkinTokens {
    pub fn to_json(&self) -> Value {
        json!({
            "bg": self.bg,
            "surface": self.surface,
            "surface_elevated": self.surface_elevated,
            "text": self.text,
            "text_muted": self.text_muted,
            "accent": self.accent,
            "accent_fg": self.accent_fg,
            "rim": self.rim,
            "stroke_dark": self.stroke_dark,
            "danger": self.danger,
            "danger_fg": self.danger_fg,
            "crest_fill": self.crest_fill,
            "crest_trim": self.crest_trim,
        })
    }
}

#[derive(Clone, Debug)]
pub struct UiSkinSpec {
    pub id: &'static str,
    pub name: &'static str,
    pub mood: &'static str,
    pub chroma_key: &'static str,
    pub dark: SkinTokens,
    pub light: SkinTokens,
}

#[derive(Clone, Debug)]
pub struct SheetItemSpec {
    pub name: &'static str,
    pub row: u8,
    pub col: u8,
    pub is_9slice: bool,
    pub cutout_interior: bool,
    pub target_size: [u32; 2],
    pub prompt_desc: &'static str,
}

#[derive(Clone, Debug)]
pub struct UiSheetRecipe {
    pub id: &'static str,
    pub name: &'static str,
    pub cols: u8,
    pub rows: u8,
    pub items: Vec<SheetItemSpec>,
}

pub fn ui_craft_rules() -> Vec<UiCraftRule> {
    vec![
        UiCraftRule {
            id: "illustrated-9-slice-chrome",
            number: 1,
            title: "Illustrated 9-Slice Chrome",
            rule: "Back modal panels, header crests, CTA buttons, progress bars, and rarity frames with sliced transparent PNGs using Enum.ScaleType.Slice and exact SliceCenter Rect.new bounds.",
            roblox_binding: "ImageLabel / ImageButton with ScaleType = Enum.ScaleType.Slice and SliceCenter = AssetIds.slices[key].slice",
            anti_pattern: "Bare flat unstyled Frame boxes for primary modals or buttons.",
        },
        UiCraftRule {
            id: "modal-lighting-blur",
            number: 2,
            title: "Modal Depth via Lighting.BlurEffect",
            rule: "Pair modal screens with a subtle scrim and Lighting.BlurEffect (Size 14-18) toggled on open and cleaned up on close so modal art pops off the 3D scene.",
            roblox_binding: "ScreenDoc.modal_blur = true -> Lighting BlurEffect + Destroying cleanup",
            anti_pattern: "Floating opaque panels directly over noisy 3D foliage/FX without depth separation.",
        },
        UiCraftRule {
            id: "glass-rim-contrast",
            number: 3,
            title: "Obsidian / Alabaster Glass + Chromatic Rim Glow",
            rule: "Use deep obsidian (#0A0D14) in Dark mode and crisp alabaster (#F7F8FA) in Light mode (Settings-only toggle) with >=5.25:1 text contrast and subtle chromatic UIStroke rims.",
            roblox_binding: "BackgroundTransparency = 0.08..0.18 + UIStroke (Thickness 1.5, semantic rim Color)",
            anti_pattern: "Low-contrast grey-on-slate text or standalone HUD light/dark toggle buttons.",
        },
        UiCraftRule {
            id: "original-header-crests",
            number: 4,
            title: "Original Architectural Header Crests",
            rule: "Crown modal and HUD headers with original architectural crest geometry (kite-wing, chamfered architrave, forged bracket, or lacquer eave) tailored to the game world.",
            roblox_binding: "HeaderCrest ImageLabel with ScaleType.Slice overlapping top panel seam",
            anti_pattern: "Flat, generic placeholder banners.",
        },
        UiCraftRule {
            id: "glossy-buttons-outlined-numerals",
            number: 5,
            title: "Glossy Metallic Buttons + Outlined Numerals",
            rule: "Render beveled CTA buttons (>=44x44px) and pair tabular counters/titles with 1.5-2px dark UIStroke outlines so numerals stay legible over bright VFX.",
            roblox_binding: "TextLabel + child UIStroke (Thickness = 1.8, ApplyStrokeMode = Contextual)",
            anti_pattern: "Sub-44px buttons or thin un-outlined numbers over particle bursts.",
        },
        UiCraftRule {
            id: "master-detail-reward-stepper",
            number: 6,
            title: "Master-Detail Modals + Reward Burst Strip + Milestone Stepper",
            rule: "Organize inspection screens as left-list / right-detail splits, center horizontal reward burst strips for rolls/drops, and track pity/goals via horizontal milestone steppers.",
            roblox_binding: "ScrollingFrame master list + detail pane + horizontal UIListLayout reward strip",
            anti_pattern: "Single-column walls of tiny text or ungrouped reward popups.",
        },
        UiCraftRule {
            id: "perimeter-mixable-mobile-first",
            number: 7,
            title: "Perimeter HUD + Progressive Disclosure + 844x390 Phone-First",
            rule: "Give each screen 1 primary job with generous breathing room; at rest show only 1-2 primary actions & essential status, tucking secondary filters, rate sheets, option rows, material ledgers, weather breakdowns, and detail panels into 1-tap popovers/drawers/toggles. Anchor navigation, currency, and action docks to perimeter safe corridors with zero HUD rail collisions and zero duplicated info, clearing the 58px TopBar and 170px mobile thumbstick/jump corners on 1920x1080, 1024x768, and 844x390.",
            roblox_binding: "ui_kit_screen_doc(layout, skin) + analyze_safe_areas verified 0 warnings (no hud_collision or mobile_crammed_hud) across all 3 viewports",
            anti_pattern: "Cramming every widget/filter/ledger/rate sheet open onto 844x390, colliding HUD rails with currency pills, duplicating info across panels, or blocking the mobile thumbstick zone.",
        },
        UiCraftRule {
            id: "image-gen-panel-coverage",
            number: 8,
            title: "Image-Gen-First Panel Coverage (>=70% Sliced Chrome)",
            rule: "Generate chrome_sheet + panels_sheet via ChatGPT Image Gen first, then bind sliced transparent PNGs to >=70% of live rendered modals, headers, tabs, buttons, progress bars, and dock tiles (ScaleType.Slice or Stretch) while every slice-backed parent container keeps BackgroundTransparency = 1 so the art, not a flat fill, defines the silhouette.",
            roblox_binding: "SliceChrome / PanelChrome / TitleRibbon ImageLabel (ScaleType = Enum.ScaleType.Slice, SliceCenter = AssetIds.slices[key].slice) inside a parent GuiObject with BackgroundTransparency = 1; verified by studio_verify_ui_craft (panel_coverage_pct >= 65, opaque_parent_violations == 0)",
            anti_pattern: "Opaque flat Frame fills painted behind sliced art, or primary buttons/tabs left as bare TextButtons with no image chrome.",
        },
        UiCraftRule {
            id: "dense-master-detail-taste",
            number: 9,
            title: "Dense Master-Detail + Multi-Column Tile Grids",
            rule: "Lay out inventory, shop, codex, and team modals as dense split-pane Master-Detail (scrolling tile grid left, inspector_card detail right) or multi-column UIGridLayout tile grids with tab_active/tab_inactive filter strips, filling the modal with purposeful content.",
            roblox_binding: "Modal = modal_glass ImageLabel + title_ribbon header + UIGridLayout (CellSize ~ 96-128px, 3-6 columns) master pane + inspector_card detail pane + btn_emerald/btn_gold CTA row",
            anti_pattern: "Dead single-card voids floating in an empty modal, or bare outline-only stacks of thin bordered boxes.",
        },
        UiCraftRule {
            id: "modern-roblox-pop-gradients",
            number: 10,
            title: "Cel-Arcade Obsidian Glass & Bold-Ink Icons",
            rule: "Craft top-tier Roblox simulator and action UI with deep midnight royal-indigo and dark-violet glass (#0D1022/#141933), chamfered specular corner accents, vibrant royal blue (#2563EB), electric cyan (#38BDF8), amethyst (#A855F7), mythic gold (#FACC15), and secret crimson (#F43F5E) rarity slot frames, crisp 2.5-3px #05070B comic ink outlines, breaking-out cartoon icons (cartoon_icons_sheet), glossy crimson [X] close buttons, frameless floating currency pills with overlapping icons, and square rarity-framed bottom hotbar slots (ZERO lime-green wireframe borders).",
            roblox_binding: "Skins 'obsidian' / 'daylight' / 'crimson' + cartoon_icons_sheet + UIGradient headers/pills + UIStroke (Thickness 2.5-3px, #05070B) + Blender PBR world props via world_kit",
            anti_pattern: "Muddy lime-green wireframe borders, plain text-only monochrome rectangle buttons without icons, heavy flat bevels, or flat block-part arenas.",
        },
    ]
}

/// Validates a `chatgpt-imagegen` invocation + prompt against Law 11 craft & hygiene gates:
/// - Rejects `--keep-tab` (close-tabs-by-default invariant).
/// - Rejects generic style buzzwords (`gouache`, `impasto`, `chiaroscuro`, `cel shaded generic`)
///   when editing with verified `--ref-image` human art refs.
/// - Rejects character-art generation with zero `--ref-image` grounding or unvetted YouTube/AI refs.
/// - Rejects graphic gore tokens.
pub fn validate_imagegen_prompt_craft(
    prompt: &str,
    ref_images: &[&str],
    flags: &[&str],
) -> Vec<(&'static str, String)> {
    let mut findings: Vec<(&'static str, String)> = Vec::new();
    let low = prompt.to_ascii_lowercase();

    if flags.iter().any(|f| f.trim() == "--keep-tab") || low.contains("--keep-tab") {
        findings.push((
            "E_UNGROUNDED_IMAGEGEN_PROMPT",
            "Forbidden --keep-tab flag detected: close automation ChatGPT tabs by default.".to_string(),
        ));
    }
    if ref_images.is_empty() && (flags.contains(&"--character-art") || low.contains("copy the exact art style")) {
        findings.push((
            "E_UNGROUNDED_IMAGEGEN_PROMPT",
            "Missing --ref-image grounding for character art generation.".to_string(),
        ));
    }
    for buzz in ["gouache", "impasto", "chiaroscuro", "cel shaded generic", "ai art"] {
        if low.contains(buzz) {
            findings.push((
                "E_UNGROUNDED_IMAGEGEN_PROMPT",
                format!("Generic style buzzword '{buzz}' overrides direct style transfer from verified --ref-image."),
            ));
        }
    }
    for gore in ["graphic gore", "severed", "decapitat", "entrails"] {
        if low.contains(gore) {
            findings.push((
                "E_UNGROUNDED_IMAGEGEN_PROMPT",
                format!("Forbidden graphic gore term '{gore}' violates Roblox mature shonen safety."),
            ));
        }
    }
    for r in ref_images {
        let rl = r.to_ascii_lowercase();
        for bad_ref in ["youtube", "yt_", "midjourney", "civitai", "ai_slop"] {
            if rl.contains(bad_ref) {
                findings.push((
                    "E_UNGROUNDED_IMAGEGEN_PROMPT",
                    format!("Unvetted reference path '{r}' matched forbidden source '{bad_ref}'."),
                ));
            }
        }
    }
    findings
}

pub fn layout_topologies() -> Vec<LayoutTopologySpec> {
    vec![
        LayoutTopologySpec {
            id: "skybridge-crest",
            name: "Skybridge Crest",
            summary: "Top-center architectural crest banner, top-right currency/pity glass pill, upper-left quick-nav rail, bottom-center primary action dock.",
            anchor_zones: &["top-center-crest", "top-right-currency", "upper-left-rail", "bottom-center-dock"],
            mobile_safe: true,
        },
        LayoutTopologySpec {
            id: "perimeter-command",
            name: "Perimeter Command",
            summary: "Top-left commander badge, top-right currency + utility orb cluster, upper-right milestone strip, bottom-center 3-slot command bar.",
            anchor_zones: &["top-left-badge", "top-right-orb", "upper-right-milestone", "bottom-center-command"],
            mobile_safe: true,
        },
        LayoutTopologySpec {
            id: "workshop-ribbon",
            name: "Workshop Ribbon",
            summary: "Top-center slim milestone stepper ribbon, top-left forge/bag quick pill, bottom-center dual-CTA crafting & inspect ribbon.",
            anchor_zones: &["top-center-stepper", "top-left-quick", "bottom-center-ribbon"],
            mobile_safe: true,
        },
        LayoutTopologySpec {
            id: "compact-mobile-split",
            name: "Compact Mobile Split",
            summary: "Phone-first split corner layout: top-left status crest, top-right currency + bag orb, bottom-center compact dual action bar leaving >=65% clear 3D stage.",
            anchor_zones: &["top-left-status", "top-right-currency", "bottom-center-dual"],
            mobile_safe: true,
        },
    ]
}

pub fn visual_skins() -> Vec<UiSkinSpec> {
    vec![
        UiSkinSpec {
            id: "obsidian",
            name: "Obsidian Glass",
            mood: "Deep midnight obsidian and royal-indigo translucent glass (#0D1022/#141933) with chamfered specular corners, electric cyan (#38BDF8), royal blue (#2563EB), amethyst (#A855F7), and mythic gold (#FACC15) accents, luminous 1.5px cyan-sapphire hairline rims, zero muddy lime wireframe borders",
            chroma_key: "#FF00FF",
            dark: SkinTokens {
                bg: "#070A16",
                surface: "#0D1022",
                surface_elevated: "#141933",
                text: "#F8FAFC",
                text_muted: "#CBD5E1",
                accent: "#38BDF8",
                accent_fg: "#05070B",
                rim: "#2563EB",
                stroke_dark: "#05070B",
                danger: "#BE123C",
                danger_fg: "#FFFFFF",
                crest_fill: "#1E1B4B",
                crest_trim: "#FACC15",
            },
            light: SkinTokens {
                bg: "#E2E8F0",
                surface: "#F8FAFC",
                surface_elevated: "#FFFFFF",
                text: "#090B10",
                text_muted: "#334155",
                accent: "#38BDF8",
                accent_fg: "#05070B",
                rim: "#2563EB",
                stroke_dark: "#05070B",
                danger: "#BE123C",
                danger_fg: "#FFFFFF",
                crest_fill: "#DBEAFE",
                crest_trim: "#CA8A04",
            },
        },
        UiSkinSpec {
            id: "daylight",
            name: "Gilded Daylight",
            mood: "Midnight navy-slate glass framed by sunlit brass architrave bevels and amber highlights, shifting cleanly to warm alabaster daylight panels",
            chroma_key: "#00FF00",
            dark: SkinTokens {
                bg: "#080D18",
                surface: "#0B1220",
                surface_elevated: "#141F33",
                text: "#F8FAFC",
                text_muted: "#CBD5E1",
                accent: "#F59E0B",
                accent_fg: "#0B1220",
                rim: "#FBBF24",
                stroke_dark: "#070B14",
                danger: "#B91C1C",
                danger_fg: "#FFFFFF",
                crest_fill: "#1B2840",
                crest_trim: "#FCD34D",
            },
            light: SkinTokens {
                bg: "#F1EFEA",
                surface: "#F7F8FA",
                surface_elevated: "#FFFFFF",
                text: "#0F172A",
                text_muted: "#475569",
                accent: "#92400E",
                accent_fg: "#FFFFFF",
                rim: "#B45309",
                stroke_dark: "#1E293B",
                danger: "#B91C1C",
                danger_fg: "#FFFFFF",
                crest_fill: "#F3EAD8",
                crest_trim: "#92400E",
            },
        },
        UiSkinSpec {
            id: "crimson",
            name: "Crimson Lacquer",
            mood: "Plum-obsidian crimson lacquer glass with rose-gold trim and warm ivory typography",
            chroma_key: "#00FF00",
            dark: SkinTokens {
                bg: "#0D0810",
                surface: "#120B14",
                surface_elevated: "#1F1424",
                text: "#FDF2F8",
                text_muted: "#E2C6D8",
                accent: "#F472B6",
                accent_fg: "#120B14",
                rim: "#F472B6",
                stroke_dark: "#09050B",
                danger: "#B91C1C",
                danger_fg: "#FFFFFF",
                crest_fill: "#2A1A30",
                crest_trim: "#F9A8D4",
            },
            light: SkinTokens {
                bg: "#F5EEF2",
                surface: "#FAF6F8",
                surface_elevated: "#FFFFFF",
                text: "#1E101A",
                text_muted: "#5B4152",
                accent: "#9D174D",
                accent_fg: "#FFFFFF",
                rim: "#BE185D",
                stroke_dark: "#1E101A",
                danger: "#B91C1C",
                danger_fg: "#FFFFFF",
                crest_fill: "#F5DFEB",
                crest_trim: "#9D174D",
            },
        },
        UiSkinSpec {
            id: "steel",
            name: "Forged Steel",
            mood: "Forged graphite foundry plates with crisp teal-emerald telemetry edges, molten ember alerts, and machined chamfers",
            chroma_key: "#FF00FF",
            dark: SkinTokens {
                bg: "#060B0D",
                surface: "#090F12",
                surface_elevated: "#111D22",
                text: "#ECFDF5",
                text_muted: "#A7F3D0",
                accent: "#2DD4BF",
                accent_fg: "#090F12",
                rim: "#14B8A6",
                stroke_dark: "#04080A",
                danger: "#B91C1C",
                danger_fg: "#FFFFFF",
                crest_fill: "#152830",
                crest_trim: "#5EEAD4",
            },
            light: SkinTokens {
                bg: "#EBF2F4",
                surface: "#F4F8F9",
                surface_elevated: "#FFFFFF",
                text: "#0C1A1F",
                text_muted: "#3B525A",
                accent: "#0F766E",
                accent_fg: "#FFFFFF",
                rim: "#0D9488",
                stroke_dark: "#0C1A1F",
                danger: "#B91C1C",
                danger_fg: "#FFFFFF",
                crest_fill: "#D8ECEF",
                crest_trim: "#0F766E",
            },
        },
        UiSkinSpec {
            id: "minimal",
            name: "Midnight Minimal",
            mood: "Minimal architectural obsidian-and-alabaster ink chrome with silver hairline bevels",
            chroma_key: "#00FF00",
            dark: SkinTokens {
                bg: "#06080D",
                surface: "#0A0D14",
                surface_elevated: "#141923",
                text: "#F7F8FA",
                text_muted: "#B8C0CC",
                accent: "#E2E8F0",
                accent_fg: "#0A0D14",
                rim: "#94A3B8",
                stroke_dark: "#05070B",
                danger: "#B91C1C",
                danger_fg: "#FFFFFF",
                crest_fill: "#1C2330",
                crest_trim: "#CBD5E1",
            },
            light: SkinTokens {
                bg: "#ECEFF4",
                surface: "#F7F8FA",
                surface_elevated: "#FFFFFF",
                text: "#0A0D14",
                text_muted: "#475569",
                accent: "#1E293B",
                accent_fg: "#FFFFFF",
                rim: "#334155",
                stroke_dark: "#0A0D14",
                danger: "#B91C1C",
                danger_fg: "#FFFFFF",
                crest_fill: "#E2E8F0",
                crest_trim: "#1E293B",
            },
        },
    ]
}

pub fn canonical_skin_id(raw: &str) -> &str {
    match raw.trim().to_ascii_lowercase().as_str() {
        "athena" => "obsidian",
        "apollo" => "daylight",
        "iris" => "crimson",
        "hephaestus" => "steel",
        "nyx" => "minimal",
        _ => raw,
    }
}

pub fn find_skin(skin_id: &str) -> Result<UiSkinSpec, String> {
    let key = canonical_skin_id(skin_id).trim().to_ascii_lowercase();
    visual_skins()
        .into_iter()
        .find(|s| s.id == key)
        .ok_or_else(|| format!("unknown UI Kit skin '{skin_id}'"))
}

pub fn find_layout(layout_id: &str) -> Result<LayoutTopologySpec, String> {
    let key = layout_id.trim().to_ascii_lowercase();
    layout_topologies()
        .into_iter()
        .find(|l| l.id == key)
        .ok_or_else(|| format!("unknown UI Kit layout topology '{layout_id}'"))
}

/// 5 distinct mandatory layout twists so games built on the True Dark ACX Obsidian Standard
/// share craft quality without cloning one cookie-cutter HUD layout.
/// The icon-only Settings gear button may live either in the top-right corner or cleanly
/// inside the side HUD rail depending on each game's chosen twist.
pub fn layout_twists() -> Vec<LayoutTwistSpec> {
    vec![
        LayoutTwistSpec {
            id: "floating_2col_left_stage",
            name: "Floating 2-Column Left Stage",
            summary: "2-column floating neon-rimmed dark HUD tile dock on the left, compact top currency strip, and open central summon/combat showcase stage.",
            hud_anchor: "left-2col-rail",
            anchor_zones: &["left-2col-hud-tiles", "top-currency-strip", "center-showcase-stage", "bottom-primary-cta"],
            settings_placement: "side_hud_rail",
            mobile_safe: true,
        },
        LayoutTwistSpec {
            id: "right_rail_dock_corner_hub",
            name: "Right Rail Dock + Corner Hub",
            summary: "Vertical action/nav tile rail anchored on the right edge, player identity and currency pills grouped top-left, and clear bottom-center combat/summon trigger.",
            hud_anchor: "right-rail",
            anchor_zones: &["top-left-corner-hub", "right-vertical-tile-rail", "bottom-center-cta"],
            settings_placement: "side_hud_rail",
            mobile_safe: true,
        },
        LayoutTwistSpec {
            id: "bottom_arc_action_deck",
            name: "Bottom Arc Action Deck",
            summary: "Slim centered top crest with currency readout and an arched bottom action deck keeping both left and right world flanks wide open.",
            hud_anchor: "bottom-center-arc",
            anchor_zones: &["top-center-slim-crest", "top-right-utility-orbs", "bottom-arc-action-deck"],
            settings_placement: "top_right_corner",
            mobile_safe: true,
        },
        LayoutTwistSpec {
            id: "split_corner_clusters",
            name: "Split Corner Clusters",
            summary: "Four compact corner clusters (top-left progression, top-right utility/events, bottom-left quick slots, bottom-right primary CTA) leaving >=70% open central viewport.",
            hud_anchor: "split-corners",
            anchor_zones: &["top-left-progression", "top-right-utility", "bottom-left-quick-actions", "bottom-right-primary-cta"],
            settings_placement: "top_right_corner",
            mobile_safe: true,
        },
        LayoutTwistSpec {
            id: "compact_drawer_wide_world",
            name: "Compact Drawer + Wide World",
            summary: "World-first minimal HUD with a collapsible top-left tile drawer toggle, slim top-right currency pill, and context-sensitive bottom action bar for wide 3D exploration.",
            hud_anchor: "collapsible-left-drawer",
            anchor_zones: &["top-left-drawer-toggle", "top-right-currency-pill", "bottom-context-cta"],
            settings_placement: "side_hud_rail",
            mobile_safe: true,
        },
    ]
}

pub fn find_layout_twist(twist_id: &str) -> Result<LayoutTwistSpec, String> {
    let key = twist_id.trim().to_ascii_lowercase();
    layout_twists()
        .into_iter()
        .find(|t| t.id == key)
        .ok_or_else(|| format!("unknown UI Kit layout twist '{twist_id}'"))
}

/// Canonical True Dark ACX Obsidian Standard preset tokens exposed alongside UI presets.
pub fn true_dark_obsidian_default_tokens() -> Value {
    json!({
        "preset": "true_dark_obsidian",
        "surfaces": {
            "bg_base": "#07080C",
            "surface": "#0C0E14",
            "surface_alt": "#12151D",
            "surface_elevated": "#181C26",
            "window_matte": "#0B0C11",
            "hud_tile": "#0B0D13",
            "hairline_stroke": "#2D3240",
        },
        "ctas": {
            "primary_violet": { "bg": "#5B21B6", "fg": "#FFFFFF" },
            "success_emerald": { "bg": "#157539", "fg": "#FFFFFF" },
            "danger_crimson": { "bg": "#B91C1C", "fg": "#FFFFFF" },
            "gold_amber": { "bg": "#AA4C08", "fg": "#FFFFFF" },
            "neutral_matte": { "bg": "#171A23", "fg": "#F3F6FA" },
        },
        "geometry": {
            "corner_radius_px": 10,
            "stroke_px": 1.5,
            "hud_tile_rim_px": 2.5,
            "depth_px": 0,
            "glossy_white_bubble_cap": false,
        },
        "readability": {
            "min_text_contrast": 5.25,
            "min_body_px": 14,
            "card_icon_px": 56,
            "scrollable_card_height_px": 150,
            "scrollable_list_containers": true,
            "matched_day_night_icons": true,
            "zero_lazy_icon_reuse": true,
        },
        "impact_animation": {
            "ban_generic_speedlines": true,
            "sakuga_impact_frame_count_range": [4, 6],
            "sakuga_impact_frame_ms": 45,
        },
        "icon_prominence": {
            "button_icon_px": 30,
            "hero_icon_px": 36,
            "icon_to_text_ratio": 1.75,
            "icon_text_gap_px": 4,
        },
        "topbar_reclamation": {
            "ignore_gui_inset": true,
            "safe_left_px": 166,
            "coregui_clearance_rect": [0, 0, 160, 54],
        },
        "mobile_craft": {
            "target_viewport": [844, 390],
            "min_hp_px": 12,
            "max_display_name_chars": 14,
            "two_col_min_width_px": 740,
            "measure_text_bounds_async": true,
        },
        "progressive_disclosure": {
            "default_enabled": true,
            "one_primary_job_per_screen": true,
            "max_resting_primary_actions": 2,
            "disclose_on_one_tap": [
                "secondary_filters",
                "rate_sheets",
                "option_rows",
                "material_ledgers",
                "weather_breakdowns",
                "detail_panels"
            ],
            "zero_hud_rail_collisions": true,
            "zero_duplicated_mobile_info": true,
            "compact_viewport": [844, 390]
        },
        "icon_workflow": {
            "preferred_mode": "style_locked_batch",
            "sheet_layouts": ["2x2", "2x1"],
            "sheet_bg_hex": "#000000",
            "store_gamepass_badge_px": 512,
            "store_gamepass_icon_fill_pct": 77,
            "unified_style_lock_for_gamepasses": true,
            "archive_before_overwrite": true,
        },
        "settings_allowed_placements": ["top_right_corner", "side_hud_rail"],
    })
}

pub fn sheet_recipes() -> Vec<UiSheetRecipe> {
    vec![
        UiSheetRecipe {
            id: "chrome_sheet",
            name: "UI Chrome Sheet (9-Slice Panels, Crests, Buttons, Bars)",
            cols: 4,
            rows: 2,
            items: vec![
                SheetItemSpec {
                    name: "modal_panel",
                    row: 0,
                    col: 0,
                    is_9slice: true,
                    cutout_interior: false,
                    target_size: [512, 320],
                    prompt_desc: "chamfered glass modal panel frame with crisp chromatic rim bevel",
                },
                SheetItemSpec {
                    name: "header_crest",
                    row: 0,
                    col: 1,
                    is_9slice: true,
                    cutout_interior: false,
                    target_size: [440, 128],
                    prompt_desc: "original architectural kite-wing header crest plaque with central diamond inlay",
                },
                SheetItemSpec {
                    name: "btn_primary",
                    row: 0,
                    col: 2,
                    is_9slice: true,
                    cutout_interior: false,
                    target_size: [320, 128],
                    prompt_desc: "glossy beveled primary action button with specular top highlight",
                },
                SheetItemSpec {
                    name: "btn_secondary",
                    row: 0,
                    col: 3,
                    is_9slice: true,
                    cutout_interior: false,
                    target_size: [320, 128],
                    prompt_desc: "sleek frosted slate secondary button with crisp metallic border",
                },
                SheetItemSpec {
                    name: "btn_danger",
                    row: 1,
                    col: 0,
                    is_9slice: true,
                    cutout_interior: false,
                    target_size: [320, 128],
                    prompt_desc: "glossy crimson metallic danger action button with subtle highlight",
                },
                SheetItemSpec {
                    name: "close_orb",
                    row: 1,
                    col: 1,
                    is_9slice: false,
                    cutout_interior: false,
                    target_size: [128, 128],
                    prompt_desc: "circular beveled glass close orb button with clean diagonal X glyph",
                },
                SheetItemSpec {
                    name: "progress_track",
                    row: 1,
                    col: 2,
                    is_9slice: true,
                    cutout_interior: false,
                    target_size: [360, 64],
                    prompt_desc: "recessed dark metallic progress bar slot track",
                },
                SheetItemSpec {
                    name: "progress_fill",
                    row: 1,
                    col: 3,
                    is_9slice: true,
                    cutout_interior: false,
                    target_size: [360, 56],
                    prompt_desc: "luminous beveled progress bar fill strip with specular gloss",
                },
            ],
        },
        UiSheetRecipe {
            id: "icons_sheet",
            name: "Game Icons Sheet (12 Cel-Shaded Vector-Crisp Icons)",
            cols: 4,
            rows: 3,
            items: vec![
                SheetItemSpec { name: "icon_summon", row: 0, col: 0, is_9slice: false, cutout_interior: true, target_size: [256, 256], prompt_desc: "winged prism summon crystal" },
                SheetItemSpec { name: "icon_deck", row: 0, col: 1, is_9slice: false, cutout_interior: true, target_size: [256, 256], prompt_desc: "fanned twin collector cards" },
                SheetItemSpec { name: "icon_battle", row: 0, col: 2, is_9slice: false, cutout_interior: true, target_size: [256, 256], prompt_desc: "crossed ceremonial duel blades" },
                SheetItemSpec { name: "icon_codex", row: 0, col: 3, is_9slice: false, cutout_interior: true, target_size: [256, 256], prompt_desc: "open scholar codex tome with bookmark" },
                SheetItemSpec { name: "icon_quest", row: 1, col: 0, is_9slice: false, cutout_interior: true, target_size: [256, 256], prompt_desc: "wax-sealed mission scroll" },
                SheetItemSpec { name: "icon_shop", row: 1, col: 1, is_9slice: false, cutout_interior: true, target_size: [256, 256], prompt_desc: "merchant pavilion awning emblem" },
                SheetItemSpec { name: "icon_settings", row: 1, col: 2, is_9slice: false, cutout_interior: true, target_size: [256, 256], prompt_desc: "precision six-tooth mechanical gear" },
                SheetItemSpec { name: "icon_rewards", row: 1, col: 3, is_9slice: false, cutout_interior: true, target_size: [256, 256], prompt_desc: "ribbon-bound gift chest" },
                SheetItemSpec { name: "icon_coin", row: 2, col: 0, is_9slice: false, cutout_interior: true, target_size: [256, 256], prompt_desc: "octagonal minted gold emblem coin" },
                SheetItemSpec { name: "icon_gem", row: 2, col: 1, is_9slice: false, cutout_interior: true, target_size: [256, 256], prompt_desc: "faceted luminous crystal gem" },
                SheetItemSpec { name: "icon_spark", row: 2, col: 2, is_9slice: false, cutout_interior: true, target_size: [256, 256], prompt_desc: "stylized energy bolt emblem" },
                SheetItemSpec { name: "icon_shield", row: 2, col: 3, is_9slice: false, cutout_interior: true, target_size: [256, 256], prompt_desc: "beveled kite guard shield" },
            ],
        },
        UiSheetRecipe {
            id: "rarity_frames_sheet",
            name: "Rarity Card Frames Sheet (Common -> Mythic + Legacy)",
            cols: 4,
            rows: 2,
            items: vec![
                SheetItemSpec { name: "frame_common", row: 0, col: 0, is_9slice: true, cutout_interior: true, target_size: [512, 712], prompt_desc: "Common brushed slate portrait card frame with hollow center" },
                SheetItemSpec { name: "frame_uncommon", row: 0, col: 1, is_9slice: true, cutout_interior: true, target_size: [512, 712], prompt_desc: "Uncommon verdigris emerald beveled portrait card frame with hollow center" },
                SheetItemSpec { name: "frame_rare", row: 0, col: 2, is_9slice: true, cutout_interior: true, target_size: [512, 712], prompt_desc: "Rare cobalt prism double-border portrait card frame with hollow center" },
                SheetItemSpec { name: "frame_epic", row: 0, col: 3, is_9slice: true, cutout_interior: true, target_size: [512, 712], prompt_desc: "Epic amethyst chamfered corner-bracket card frame with hollow center" },
                SheetItemSpec { name: "frame_legendary", row: 1, col: 0, is_9slice: true, cutout_interior: true, target_size: [512, 712], prompt_desc: "Legendary gilded solar architrave card frame with hollow center" },
                SheetItemSpec { name: "frame_mythic", row: 1, col: 1, is_9slice: true, cutout_interior: true, target_size: [512, 712], prompt_desc: "Mythic iridescent cyan-magenta winged crest card frame with hollow center" },
                SheetItemSpec { name: "frame_legacy", row: 1, col: 2, is_9slice: true, cutout_interior: true, target_size: [512, 712], prompt_desc: "Legacy ivory-and-gold filigree heirloom card frame with hollow center" },
            ],
        },
        UiSheetRecipe {
            id: "card_borders_sheet",
            name: "Sleek Edge-Hugging Collector Card Borders Sheet (Common -> Mythic + Legacy)",
            cols: 4,
            rows: 2,
            items: vec![
                SheetItemSpec {
                    name: "border_common",
                    row: 0,
                    col: 0,
                    is_9slice: true,
                    cutout_interior: true,
                    target_size: [512, 712],
                    prompt_desc: "sleek ultra-thin Common brushed pewter edge-hugging collector card border with crisp chamfered corner notches, side border thickness <=6%, >=88% open hollow chroma-key window",
                },
                SheetItemSpec {
                    name: "border_uncommon",
                    row: 0,
                    col: 1,
                    is_9slice: true,
                    cutout_interior: true,
                    target_size: [512, 712],
                    prompt_desc: "sleek ultra-thin Uncommon emerald double-pinline edge-hugging collector card border with stepped corner notches, side border thickness <=6%, >=88% open hollow chroma-key window",
                },
                SheetItemSpec {
                    name: "border_rare",
                    row: 0,
                    col: 2,
                    is_9slice: true,
                    cutout_interior: true,
                    target_size: [512, 712],
                    prompt_desc: "sleek ultra-thin Rare sapphire edge-hugging collector card border with twin-blade upper wing fins and lower corner chevrons, side border thickness <=6%, >=88% open hollow chroma-key window",
                },
                SheetItemSpec {
                    name: "border_epic",
                    row: 0,
                    col: 3,
                    is_9slice: true,
                    cutout_interior: true,
                    target_size: [512, 712],
                    prompt_desc: "sleek ultra-thin Epic violet sigil corner-bracket edge-hugging collector card border with geometric inlaid corner wards, side border thickness <=7%, >=88% open hollow chroma-key window",
                },
                SheetItemSpec {
                    name: "border_legendary",
                    row: 1,
                    col: 0,
                    is_9slice: true,
                    cutout_interior: true,
                    target_size: [512, 712],
                    prompt_desc: "sleek ultra-thin Legendary amber temple corner-filigree edge-hugging collector card border with slim top architrave keystone, side border thickness <=7%, >=88% open hollow chroma-key window",
                },
                SheetItemSpec {
                    name: "border_mythic",
                    row: 1,
                    col: 1,
                    is_9slice: true,
                    cutout_interior: true,
                    target_size: [512, 712],
                    prompt_desc: "sleek ultra-thin Mythic iridescent cyan-magenta celestial prism top crest and corner energy wisps edge-hugging collector card border, side border thickness <=8%, >=88% open hollow chroma-key window",
                },
                SheetItemSpec {
                    name: "border_legacy",
                    row: 1,
                    col: 2,
                    is_9slice: true,
                    cutout_interior: true,
                    target_size: [512, 712],
                    prompt_desc: "sleek ultra-thin Legacy alabaster-gold triumphal corner crown edge-hugging collector card border with heirloom clasp, side border thickness <=8%, >=88% open hollow chroma-key window",
                },
            ],
        },
        UiSheetRecipe {
            id: "panels_sheet",
            name: "Image-Gen Panels Sheet (Modal Glass, Title Ribbon, Tabs, CTA Buttons, Dock Tile, Inspector Card)",
            cols: 4,
            rows: 2,
            items: vec![
                SheetItemSpec {
                    name: "modal_glass",
                    row: 0,
                    col: 0,
                    is_9slice: true,
                    cutout_interior: false,
                    target_size: [512, 320],
                    prompt_desc: "sleek jet-black obsidian translucent modal panel with thin vibrant neon-gradient outer rim glow and crisp minimal bevels",
                },
                SheetItemSpec {
                    name: "title_ribbon",
                    row: 0,
                    col: 1,
                    is_9slice: true,
                    cutout_interior: false,
                    target_size: [512, 128],
                    prompt_desc: "dramatic breaking-out diagonal angular slash-crest header banner with a radiant geometric flare accent on the left, crisp angular geometry",
                },
                SheetItemSpec {
                    name: "tab_active",
                    row: 0,
                    col: 2,
                    is_9slice: true,
                    cutout_interior: false,
                    target_size: [256, 96],
                    prompt_desc: "single brushed metallic gold beveled filter tab plate with specular sheen",
                },
                SheetItemSpec {
                    name: "tab_inactive",
                    row: 0,
                    col: 3,
                    is_9slice: true,
                    cutout_interior: false,
                    target_size: [256, 96],
                    prompt_desc: "single brushed dark titanium steel beveled filter tab plate",
                },
                SheetItemSpec {
                    name: "btn_emerald",
                    row: 1,
                    col: 0,
                    is_9slice: true,
                    cutout_interior: false,
                    target_size: [320, 112],
                    prompt_desc: "glossy emerald-green beveled primary call-to-action button with top specular sheen",
                },
                SheetItemSpec {
                    name: "btn_gold",
                    row: 1,
                    col: 1,
                    is_9slice: true,
                    cutout_interior: false,
                    target_size: [320, 112],
                    prompt_desc: "glossy amber-gold metallic call-to-action button with top specular sheen",
                },
                SheetItemSpec {
                    name: "dock_tile",
                    row: 1,
                    col: 2,
                    is_9slice: true,
                    cutout_interior: false,
                    target_size: [160, 160],
                    prompt_desc: "glossy dark obsidian square hotkey dock tile with diagonal glass reflection and crisp rim",
                },
                SheetItemSpec {
                    name: "inspector_card",
                    row: 1,
                    col: 3,
                    is_9slice: true,
                    cutout_interior: false,
                    target_size: [440, 320],
                    prompt_desc: "sleek dark translucent detail inspector sub-panel frame with glowing accent edge",
                },
            ],
        },
        UiSheetRecipe {
            id: "cartoon_icons_sheet",
            name: "Stylized Anime RPG Icon Pack (12 Studio-Lit Icons)",
            cols: 4,
            rows: 3,
            items: vec![
                SheetItemSpec { name: "icon_backpack", row: 0, col: 0, is_9slice: false, cutout_interior: false, target_size: [512, 512], prompt_desc: "sleek obsidian leather and brass adventure backpack with crisp specular bevels and subtle rim highlight" },
                SheetItemSpec { name: "icon_summon", row: 0, col: 1, is_9slice: false, cutout_interior: false, target_size: [512, 512], prompt_desc: "radiant violet-cyan crystal summon star prism with inner luminescence and polished facet highlights" },
                SheetItemSpec { name: "icon_swords", row: 0, col: 2, is_9slice: false, cutout_interior: false, target_size: [512, 512], prompt_desc: "crossed brushed silver and sapphire anime blades with sculpted gold hilts and clean rim light" },
                SheetItemSpec { name: "icon_shop", row: 0, col: 3, is_9slice: false, cutout_interior: false, target_size: [512, 512], prompt_desc: "emerald and gold merchant gift pouch with silk ribbon and frosted crystal clasp" },
                SheetItemSpec { name: "icon_coin", row: 1, col: 0, is_9slice: false, cutout_interior: false, target_size: [512, 512], prompt_desc: "beveled minted gold emblem coin with subtle brushed metal rim sheen" },
                SheetItemSpec { name: "icon_gem", row: 1, col: 1, is_9slice: false, cutout_interior: false, target_size: [512, 512], prompt_desc: "faceted amethyst-cyan crystal gem with crisp internal refraction and specular edge" },
                SheetItemSpec { name: "icon_clover", row: 1, col: 2, is_9slice: false, cutout_interior: false, target_size: [512, 512], prompt_desc: "sculpted translucent emerald luck charm clover with gold core filigree" },
                SheetItemSpec { name: "icon_potion", row: 1, col: 3, is_9slice: false, cutout_interior: false, target_size: [512, 512], prompt_desc: "glowing sapphire glass elixir vial with cork stopper and luminous liquid core" },
                SheetItemSpec { name: "icon_crown", row: 2, col: 0, is_9slice: false, cutout_interior: false, target_size: [512, 512], prompt_desc: "sculpted royal gold and sapphire spire crown with crisp metallic bevels" },
                SheetItemSpec { name: "icon_scroll", row: 2, col: 1, is_9slice: false, cutout_interior: false, target_size: [512, 512], prompt_desc: "rolled ivory quest parchment bound with ruby crystal wax seal and gold end-caps" },
                SheetItemSpec { name: "icon_portal", row: 2, col: 2, is_9slice: false, cutout_interior: false, target_size: [512, 512], prompt_desc: "electric cyan crystal gateway ring swirling around an obsidian stone vortex" },
                SheetItemSpec { name: "icon_gear", row: 2, col: 3, is_9slice: false, cutout_interior: false, target_size: [512, 512], prompt_desc: "precision-milled brushed titanium mechanical gear with glowing sapphire core hub" },
            ],
        },
        UiSheetRecipe {
            id: "anime_faces_sheet",
            name: "Cel-Shaded Anime Face Decals Sheet (8 Expressive Character Faces)",
            cols: 4,
            rows: 2,
            items: vec![
                SheetItemSpec { name: "face_hero_determined", row: 0, col: 0, is_9slice: false, cutout_interior: true, target_size: [256, 256], prompt_desc: "determined shonen hero anime face decal with sapphire-cyan eyes, crisp white catchlights, sharp brows, and confident mouth" },
                SheetItemSpec { name: "face_hero_smirk", row: 0, col: 1, is_9slice: false, cutout_interior: true, target_size: [256, 256], prompt_desc: "bold smirking anime warrior face decal with sky-blue gradient irises, angled brows, and playful grin" },
                SheetItemSpec { name: "face_rival_fierce", row: 0, col: 2, is_9slice: false, cutout_interior: true, target_size: [256, 256], prompt_desc: "intense anime rival face decal with glowing electric-cyan narrowed eyes, furrowed brows, and battle scowl" },
                SheetItemSpec { name: "face_rival_crimson", row: 0, col: 3, is_9slice: false, cutout_interior: true, target_size: [256, 256], prompt_desc: "crimson-eyed anime boss face decal with ruby-gold iris gradient, sharp lashes, and fierce smirk" },
                SheetItemSpec { name: "face_merchant_cheerful", row: 1, col: 0, is_9slice: false, cutout_interior: true, target_size: [256, 256], prompt_desc: "cheerful anime shopkeeper face decal with bright emerald eyes, open smile, and subtle cheek blush" },
                SheetItemSpec { name: "face_mage_calm", row: 1, col: 1, is_9slice: false, cutout_interior: true, target_size: [256, 256], prompt_desc: "calm mystical anime mage face decal with amethyst-violet luminous eyes and serene smile" },
                SheetItemSpec { name: "face_crusader_gold", row: 1, col: 2, is_9slice: false, cutout_interior: true, target_size: [256, 256], prompt_desc: "celestial crusader anime face decal with radiant gold eyes, sharp heroic brows, and stoic mouth" },
                SheetItemSpec { name: "face_shadow_glow", row: 1, col: 3, is_9slice: false, cutout_interior: true, target_size: [256, 256], prompt_desc: "shadow-slayer anime face decal with dark-masked lower shadow and glowing ice-cyan eyes" },
            ],
        },
    ]
}

pub fn find_sheet_recipe(sheet_id: &str) -> Result<UiSheetRecipe, String> {
    let key = sheet_id.trim().to_ascii_lowercase();
    sheet_recipes()
        .into_iter()
        .find(|r| r.id == key)
        .ok_or_else(|| format!("unknown UI Kit sheet recipe '{sheet_id}'"))
}

pub fn slice_items_for_recipe(sheet_id: &str) -> Result<Vec<Value>, String> {
    let recipe = find_sheet_recipe(sheet_id)?;
    let is_borders = recipe.id == "card_borders_sheet";
    Ok(recipe
        .items
        .into_iter()
        .map(|it| {
            let mut obj = json!({
                "name": it.name,
                "row": it.row,
                "col": it.col,
                "rows": recipe.rows,
                "cols": recipe.cols,
                "is_9slice": it.is_9slice,
                "cutout_interior": it.cutout_interior,
                "target_size": it.target_size,
            });
            if is_borders {
                obj["pad_px"] = json!(2);
            }
            obj
        })
        .collect())
}

/// Build a single-line, zero-text ChatGPT Image Gen prompt
/// on a flat uniform chroma-key background for clean alpha cutout and auto-slicing.
pub fn build_ui_sheet_prompt(skin_id: &str, sheet_id: &str) -> Result<String, String> {
    let skin = find_skin(skin_id)?;
    let recipe = find_sheet_recipe(sheet_id)?;
    let items_list: Vec<&str> = recipe.items.iter().map(|i| i.prompt_desc).collect();
    let joined = items_list.join("; ");
    let chroma = if recipe.id == "card_borders_sheet" {
        "#00FF00"
    } else {
        skin.chroma_key
    };
    let is_flagship_glass = skin.id == "obsidian"
        || recipe.id == "cartoon_icons_sheet";
    let style_clause = if is_flagship_glass {
        "Sleek anime obsidian glass style: deep midnight indigo and dark slate translucent panels (#0D1022/#141933) with razor-thin 1.5px luminous outer rim highlights (electric cyan #38BDF8, royal blue #2563EB, amethyst #A855F7, mythic gold #FACC15, secret crimson #F43F5E), glossy crimson crystal [X] close orb, subtle gradient sheen, and studio-lit beveled metallic/crystal RPG icons; ZERO lime-green wireframe borders, ZERO thick black comic outlines, ZERO monochrome flat rectangles"
    } else {
        "razor-sharp crisp vector-painted bevels and studio-lit specular highlights"
    };
    let raw = format!(
        "2D game UI asset set in {} aesthetic ({}), cleanly arranged in an evenly spaced {}x{} grid with generous gutters on a flat uniform {} chroma-key background for clean alpha cutout, {}, containing: {}, strictly zero text, no letters, no numbers, no watermarks, no logos, clean geometric shapes, {SAFE_ART_RULE}",
        skin.name,
        skin.mood,
        recipe.cols,
        recipe.rows,
        chroma,
        style_clause,
        joined
    );
    Ok(raw
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" "))
}

/// Build a single-line transparent 512x512 studio-lit prompt for one individual UI icon
/// (`mode: "per_icon"` — avoids sprite-sheet packing bleed and magenta chroma artifacts).
pub fn build_single_icon_prompt(
    skin_id: &str,
    icon_name: &str,
    variant_theme: Option<&str>,
) -> Result<String, String> {
    build_single_icon_prompt_for(skin_id, icon_name, variant_theme, false)
}

/// With `has_refs`, the attached references own the look: the skin's mood and material wording is
/// dropped so it cannot outweigh them.
pub fn build_single_icon_prompt_for(
    skin_id: &str,
    icon_name: &str,
    variant_theme: Option<&str>,
    has_refs: bool,
) -> Result<String, String> {
    let skin = find_skin(skin_id)?;
    let key = icon_name.trim().to_ascii_lowercase();
    let stem = key.strip_prefix("icon_").unwrap_or(&key);
    // Exact sheet item names keep their sheet description; bare words ("coin") get the object one.
    let items: Vec<_> = sheet_recipes().into_iter().flat_map(|r| r.items).collect();
    let desc = items
        .iter()
        .find(|it| it.name == key)
        .map(|it| it.prompt_desc.to_string())
        .or_else(|| icon_kind_desc(stem).map(String::from))
        .or_else(|| items.iter().find(|it| it.name.strip_prefix("icon_") == Some(stem)).map(|it| it.prompt_desc.to_string()))
        .unwrap_or_else(|| format!("a bold, instantly recognizable {} object drawn with its most iconic features", stem.replace('_', " ")));
    let theme_label = variant_theme
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or(skin.name);
    let bg = if desc.contains("green") || desc.contains("emerald") || desc.contains("clover") { "#FF00FF magenta" } else { "#00FF00 green" };
    let (kind_prefix, look) = if has_refs {
        (
            "game UI icon",
            "drawn in exactly the art style of the attached reference images (their outline weight, shading, saturation and glints), ".to_string(),
        )
    } else {
        (
            "3D anime RPG game UI icon",
            format!("in '{theme_label}' aesthetic ({}; the aesthetic name sets colour and mood only, never add objects from it), thick dark outline, 3-tone shading with a specular glint, sculpted glossy PBR glass and brushed metal shaders, studio key plus cyan/gold rim lighting, soft inner radiance, ", skin.mood),
        )
    };
    let raw = format!(
        "Single centered 512x512 {kind_prefix} of {desc} {look}subject fills about 80% of the frame, unique silhouette specific to this icon kind (gem, potion, shield, egg, sword...) with no shared plate, badge or rounded-square backing shape, drawn on a perfectly flat uniform pure {bg} background with no gradient, no shadow on the background and no floor (the background is removed afterwards, so never use that colour inside the icon), strictly zero text, no letters, no numbers, no watermarks, {SAFE_ART_RULE}",
    );
    Ok(raw.split_whitespace().collect::<Vec<_>>().join(" "))
}

/// Build a single-line spaced pure `#000000` black `2x2` or `2x1` style-locked icon sheet prompt.
/// Used for batched UI icon generation (HUD, potions, upgrades, skills, and Store/in-game GamePass
/// badges) from ONE style-lock reference (`--ref-image`), yielding 2-4 crisp icons per turn with
/// identical linework, cel shading, and zero baked boxes or text.
pub fn build_style_locked_icon_sheet_prompt(
    layout: &str,
    items: &[(&str, &str)],
) -> Result<String, String> {
    let norm = layout.trim().to_ascii_lowercase();
    let (header, slots, suffix) = match norm.as_str() {
        "2x2" => {
            if items.len() != 4 {
                return Err(format!("2x2 style-locked icon sheet requires exactly 4 items, got {}", items.len()));
            }
            (
                "Square 1:1 2x2 game icon sheet containing exactly four isolated anime UI icons placed cleanly in four equal quadrants on a completely flat solid pure pitch-black #000000 background with wide empty pure-black gutters and margins around every icon.",
                vec!["Top-left quadrant", "Top-right quadrant", "Bottom-left quadrant", "Bottom-right quadrant"],
                "All four icons must share identical thick black manga ink line weight, vibrant anime cel-shaded rendering, crisp clean edges, generous pure #000000 black spacing between quadrants, zero cropping, zero boxes or frames, and zero text, letters, or numbers anywhere.",
            )
        }
        "2x1" => {
            if items.len() != 2 {
                return Err(format!("2x1 style-locked icon sheet requires exactly 2 items, got {}", items.len()));
            }
            (
                "Landscape 16:9 2x1 game icon sheet containing exactly two isolated anime UI icons placed side-by-side (one centered in the left half, one centered in the right half) on a completely flat solid pure pitch-black #000000 background with wide empty pure-black space separating them and generous pure-black margins all around.",
                vec!["Left half", "Right half"],
                "Both icons must share identical thick black manga ink line weight, vibrant anime cel-shaded rendering, crisp clean edges, generous pure #000000 black spacing between left and right halves, zero cropping, zero boxes or frames, and zero text, letters, or numbers anywhere.",
            )
        }
        _ => return Err(format!("unsupported style-locked icon sheet layout '{layout}' (expected 2x2 or 2x1)")),
    };
    let mut item_clauses = Vec::with_capacity(items.len());
    for ((_, desc), slot_label) in items.iter().zip(slots.iter()) {
        let clean = desc.trim();
        if clean.is_empty() {
            return Err(format!("empty icon description for {slot_label}"));
        }
        item_clauses.push(format!("{slot_label}: {clean}."));
    }
    let style_clause = "Copy ONLY the bold hand-inked anime/manga cel-shaded icon art style from attached reference image 1 verbatim: thick bold black ink outlines, sharp angled black comic ink shadow creases, vivid high-saturation multi-tone anime gradient fills, razor-sharp diagonal glossy white cel-shaded highlights, and punchy slightly tilted game-HUD silhouettes. CRITICAL: do NOT draw any square button boxes, rounded frames, neon borders, brown backgrounds, panels, grid lines, keybind badges, text, letters, numbers, or fuzzy smoke haze on the black background \u{2014} ONLY the crisp isolated icons floating on pure #000000 black.";
    let raw = format!(
        "{header} {style_clause} {} {suffix} {SAFE_ART_RULE}",
        item_clauses.join(" ")
    );
    Ok(raw.split_whitespace().collect::<Vec<_>>().join(" "))
}

/// Every generation prompt carries this. It names no banned category on purpose: naming one pulls the
/// image model toward it. Blood, gore, substances and revealing outfits are caught by the check that
/// runs after generation (`content_safety_ai`), not by the prompt.
pub const SAFE_ART_RULE: &str = "family-friendly all-ages art";

/// Instruction appended when reference images are attached: transfer style only, never subjects.
pub const REF_STYLE_INSTRUCTION: &str = "Study the attached reference images ONLY for icon art style: outline weight, shading steps, colour saturation, glint placement and polish. Copy no objects, subjects, logos or layout from them; draw only the icon requested above.";

/// Detailed object descriptions for common simulator/anime-game icon kinds (object, colours, shading).
fn icon_kind_desc(stem: &str) -> Option<&'static str> {
    Some(match stem {
        "rock" => "a chunky faceted grey-blue boulder with a bright chipped cyan-white top facet, dark crack lines and a few small flying pebbles",
        "pickaxe" => "a heavy steel pickaxe with a curved glossy cyan-steel head, warm wooden handle with a gold grip band and a bright edge glint",
        "egg" => "a large cream egg with bold coloured spots, a glowing crack line leaking warm light and a soft pastel gradient shell",
        "pet" => "a chibi pet creature head with huge glossy eyes carrying two highlights, rosy cheeks, one oversized ear and a tiny smile",
        "potion" => "a round-bellied glass potion flask with a cork stopper, glowing violet liquid, rising bubbles and a bright glass highlight",
        "crown" => "a royal gold crown with five points, a red gem in the centre, small blue jewels on the tips and a glossy bevel",
        "chest" => "a wooden treasure chest with gold corner plates and a keyhole, lid slightly open with golden light spilling out",
        "shop" => "a market stall with a red-and-white striped awning, a hanging gold coin sign and a small crate of goods",
        "boost" => "a bold lightning bolt in bright yellow with an orange core, wrapped in a ring of upward speed arrows and sparkles",
        "rebirth" => "a circular double-arrow loop in glowing cyan-white around a small flaming phoenix feather, radiating light",
        "coin" => "a thick gold coin with a raised rim, an embossed star in the middle, a bright rim light and a small edge glint",
        "gem" => "a large faceted cyan diamond-cut gem with white inner highlights, darker blue lower facets and a crisp specular glint",
        "sword" => "a long steel sword with a gold crossguard, blue grip and a bright blade edge glint",
        "heart" => "a plump glossy red heart with a pink highlight and a darker crimson lower edge",
        "star" => "a chunky five-point gold star with a lighter centre bevel and a bright sparkle",
        "trophy" => "a gold trophy cup with two curved handles on a small marble base, a bright star badge and a polished shine",
        "key" => "an ornate gold key with a round clover-shaped bow, a toothed blade and a bright edge highlight",
        "gift" => "a gift box with a bold red ribbon and bow on a violet box, a small sparkle and a glossy lid highlight",
        _ => return None,
    })
}

/// Build a single-line prompt for reference-screenshot-guided UI kit variants (`--mode edit --ref-image ...`).
/// When `ref_count > 0`, instructs the image generator to study the attached screenshot(s) for
/// layout hierarchy, stroke weight, outline, and gloss while producing a tweaked, distinct original
/// variant (NOT a 1:1 clone) in the target theme/palette on a uniform chroma-key background.
pub fn build_ui_variant_prompt(
    skin_id: &str,
    sheet_id: &str,
    variant_theme: Option<&str>,
    ref_count: usize,
) -> Result<String, String> {
    let skin = find_skin(skin_id)?;
    let recipe = find_sheet_recipe(sheet_id)?;
    let theme_clean = variant_theme
        .map(str::trim)
        .filter(|s| !s.is_empty());
    if ref_count == 0 && theme_clean.is_none() {
        return build_ui_sheet_prompt(skin.id, recipe.id);
    }
    let items_list: Vec<&str> = recipe.items.iter().map(|i| i.prompt_desc).collect();
    let joined = items_list.join("; ");
    let chroma = if recipe.id == "card_borders_sheet" {
        "#00FF00"
    } else {
        skin.chroma_key
    };
    let theme_desc = theme_clean.unwrap_or(skin.name);
    let palette_desc = format!(
        "surface {}, accent {}, rim {}, outline {}",
        skin.dark.surface, skin.dark.accent, skin.dark.rim, skin.dark.stroke_dark
    );
    let ref_clause = if ref_count > 0 {
        format!(
            "Using the {ref_count} attached reference screenshot(s) strictly as a layout hierarchy, stroke weight, outline, and gloss guide, produce a tweaked, distinct original variant (NOT a 1:1 clone) in '{theme_desc}' theme ({palette_desc})"
        )
    } else {
        format!("In '{theme_desc}' theme ({palette_desc})")
    };
    let skin_spec = if skin.id == "obsidian" || recipe.id == "cartoon_icons_sheet" {
        "Sleek anime obsidian glass panels (#0D1022/#141933) with 1.5px luminous cyan/royal-blue/amethyst/gold gradient rims, chamfered specular corners, studio-lit metallic/crystal RPG icons, glossy crimson close orb, ZERO lime-green wireframe borders, and ZERO thick comic outlines"
    } else {
        skin.mood
    };
    let raw = format!(
        "{ref_clause}, formatted as a 2D game UI sprite sheet in {} aesthetic ({}), evenly spaced {}x{} grid with generous gutters on a flat uniform {} chroma-key background for clean alpha cutout, containing: {}, strictly zero text, no letters, no numbers, no watermarks, no copied logos, {SAFE_ART_RULE}",
        skin.name,
        skin_spec,
        recipe.cols,
        recipe.rows,
        chroma,
        joined
    );
    Ok(raw.split_whitespace().collect::<Vec<_>>().join(" "))
}

fn srgb_channel_to_linear(c: u8) -> f64 {
    let v = f64::from(c) / 255.0;
    if v <= 0.03928 {
        v / 12.92
    } else {
        ((v + 0.055) / 1.055).powf(2.4)
    }
}

fn parse_hex_rgb(hex: &str) -> Option<[u8; 3]> {
    let clean = hex.trim().trim_start_matches('#');
    if clean.len() != 6 {
        return None;
    }
    let r = u8::from_str_radix(&clean[0..2], 16).ok()?;
    let g = u8::from_str_radix(&clean[2..4], 16).ok()?;
    let b = u8::from_str_radix(&clean[4..6], 16).ok()?;
    Some([r, g, b])
}

/// Compute WCAG 2.1 contrast ratio (1.0 .. 21.0) between two `#RRGGBB` hex colors.
pub fn wcag_contrast_ratio(fg_hex: &str, bg_hex: &str) -> f64 {
    let Some([fr, fg, fb]) = parse_hex_rgb(fg_hex) else {
        return 1.0;
    };
    let Some([br, bg, bb]) = parse_hex_rgb(bg_hex) else {
        return 1.0;
    };
    let lum = |r: u8, g: u8, b: u8| -> f64 {
        0.2126 * srgb_channel_to_linear(r)
            + 0.7152 * srgb_channel_to_linear(g)
            + 0.0722 * srgb_channel_to_linear(b)
    };
    let l1 = lum(fr, fg, fb);
    let l2 = lum(br, bg, bb);
    let (hi, lo) = if l1 >= l2 { (l1, l2) } else { (l2, l1) };
    (hi + 0.05) / (lo + 0.05)
}

pub fn presets_json() -> Value {
    let rules: Vec<Value> = ui_craft_rules()
        .into_iter()
        .map(|r| {
            json!({
                "id": r.id,
                "number": r.number,
                "title": r.title,
                "rule": r.rule,
                "roblox_binding": r.roblox_binding,
                "anti_pattern": r.anti_pattern,
            })
        })
        .collect();
    let layouts: Vec<Value> = layout_topologies()
        .into_iter()
        .map(|l| {
            json!({
                "id": l.id,
                "name": l.name,
                "summary": l.summary,
                "anchor_zones": l.anchor_zones,
                "mobile_safe": l.mobile_safe,
            })
        })
        .collect();
    let skins: Vec<Value> = visual_skins()
        .into_iter()
        .map(|s| {
            json!({
                "id": s.id,
                "name": s.name,
                "mood": s.mood,
                "chroma_key": s.chroma_key,
                "dark": s.dark.to_json(),
                "light": s.light.to_json(),
            })
        })
        .collect();
    let sheets: Vec<Value> = sheet_recipes()
        .into_iter()
        .map(|r| {
            json!({
                "id": r.id,
                "name": r.name,
                "cols": r.cols,
                "rows": r.rows,
                "item_count": r.items.len(),
                "items": r.items.iter().map(|i| json!({
                    "name": i.name,
                    "is_9slice": i.is_9slice,
                    "cutout_interior": i.cutout_interior,
                    "target_size": i.target_size,
                })).collect::<Vec<_>>(),
            })
        })
        .collect();
    let twists: Vec<Value> = layout_twists()
        .into_iter()
        .map(|t| {
            json!({
                "id": t.id,
                "name": t.name,
                "summary": t.summary,
                "hud_anchor": t.hud_anchor,
                "anchor_zones": t.anchor_zones,
                "settings_placement": t.settings_placement,
                "settings_allowed_placements": ["top_right_corner", "side_hud_rail"],
                "mobile_safe": t.mobile_safe,
            })
        })
        .collect();
    json!({
        "ok": true,
        "craft_rules": rules,
        "layouts": layouts,
        "layout_twists": twists,
        "true_dark_default_tokens": true_dark_obsidian_default_tokens(),
        "skins": skins,
        "sheets": sheets,
        "external_adapters": [
            "chatgpt-browser-cli",
            "openai-images-http",
            "recraft-v3-ui",
            "layer-ai-ui",
            "scenario-game-ui",
        ],
    })
}

pub fn prompt_guidance() -> &'static str {
    "UI Craft (10 Rules + Law 11 + True Dark ACX Obsidian + Progressive Disclosure & Anti-Cramming default, zero copying): Progressive Disclosure is mandatory everywhere — stop trying to cram every widget onto one screen (especially mobile 844x390): give each screen 1 primary job with generous breathing room, show only 1-2 primary actions & essential status at rest, tuck secondary filters, rate sheets, option rows, material ledgers, weather breakdowns, and detail panels into 1-tap popovers/drawers/toggles, and enforce zero HUD rail collisions and zero duplicated info on 844x390. Default preset uses matte obsidian surfaces (#07080C/#0C0E14/#12151D/#181C26), 1.5px #2D3240 hairline stroke, 10px radius, lipPx=0 (zero glossy white bubble cap), saturated emerald (#157539)/royal-violet (#5B21B6)/crimson (#B91C1C) CTAs (>=5.25:1 contrast), icon-prominent controls (30px button / 36px hero icons at 1.75x text with 4px gap), reclaimed Roblox topbar lane (IgnoreGuiInset=true, X>=166px keeping 0..160x54 clear), zoomed readability (14px+ body, 12px+ phone HP, TextService:GetTextBoundsAsync sizing, layout-driven CanvasSize under UIScale, 56px icons, 150px scrollable cards), matched Day+Night style-locked icons (zero lazy icon reuse; same .acx single-ref style lock for HUD, potions, upgrades, skills, AND GamePass Store badges), mandatory per-game layout twist (floating_2col_left_stage|right_rail_dock_corner_hub|bottom_arc_action_deck|split_corner_clusters|compact_drawer_wide_world; Settings gear lives either top-right corner or inside the side HUD rail), and 4-6 frame Sakuga Impact Frames (~45ms/frame, ZERO sloppy generic spinning speedlines). ui_kit_presets/ui_kit_generate -> transparent 512px Blender/AI icons & 9-slice chrome + AssetIds.slices (chrome_sheet, panels_sheet, icons_sheet, cartoon_icons_sheet, card_borders_sheet -> card-borders/*), BlurEffect modal depth, >=5.25:1 Dark/Light glass, >=44px CTA + clean paired fonts, Master-Detail + 844x390 safe; render full-bleed edge-to-edge ImageLabel portraits (UDim2.fromScale(1, 1), Enum.ScaleType.Crop) overlaid with sleek card-borders/* + clean perimeter icon docks + square rarity-framed bottom hotbar, using default skin 'obsidian' (\"Obsidian Glass\") or 'daylight'|'crimson'|'steel'|'minimal', native 1.5px UIGradient hairline rims, studio-lit PBR icons (provider:\"blender_studio_3d\" or batched #000000 2x2/2x1 style-locked sheets + mode:\"per_icon\"), frameless glowing currency pills, and sculpted PBR worlds (NEVER lime-green wireframe borders or procedural placeholder icons). Anime Card & 24 FPS Stop-Motion Default (Law 11 / anime-art-forge + scripts/anime_art_forge.py): transfer brushwork/lighting directly from verified human refs with varied camera angles, 2-arm canonical weapon checks, 1-poster store thumbnails, 3x(2x2) chained 12f@24FPS Stand Attacks in StandAttackPlayerKit (FX: FULL|FAST|OFF auto-FAST AFK bypass), Dual SkillTreeKit (12 constellation topologies + headshot avatars), CinematicCutInKit (TitleContent wrapper + face clearance + Sakuga impact frames), SanctumBackdropKit 90% glass, NEVER --keep-tab. Image-Gen-First & Reference Variants: pass reference_paths (world/ + ui/) when available; generate real UI icons via ui_kit_generate {\"skin\":\"obsidian\",\"provider\":\"blender_studio_3d\"} or {\"skin\":\"obsidian\",\"provider\":\"chatgpt-browser-cli\",\"mode\":\"per_icon\",\"procedural_fallback\":false}; bind >=70% to sliced/studio PNGs with BackgroundTransparency = 1 on slice-backed parents; verify via studio_verify_ui_craft."
}

fn collect_explicit_ui_refs(body: &Value) -> Vec<String> {
    let mut out = Vec::new();
    let mut push_unique = |raw: &str| {
        let t = raw.trim();
        if !t.is_empty() && !out.iter().any(|p| p == t) && out.len() < 8 {
            out.push(t.to_string());
        }
    };
    for key in ["reference_screenshots", "reference_images", "ref_images", "references"] {
        if let Some(arr) = body.get(key).and_then(Value::as_array) {
            for v in arr {
                if let Some(s) = v.as_str() {
                    push_unique(s);
                }
            }
        }
    }
    for key in ["reference_screenshot", "reference_image", "ref_image"] {
        if let Some(s) = body.get(key).and_then(Value::as_str) {
            push_unique(s);
        }
    }
    out
}

/// Up to 4 reference images the agent saved for this game (the style lock).
fn project_ui_references(root: &Path) -> Vec<String> {
    crate::style_lock::refs(root)
}

/// Generate (or slice an existing) UI Kit asset sheet + build the matching mixable ScreenDoc.
pub fn generate_ui_kit(
    root: &Path,
    store: &SecretStore,
    project_id: Option<&str>,
    body: &Value,
) -> Result<Value, Oc> {
    let skin_id = body
        .get("skin")
        .and_then(Value::as_str)
        .unwrap_or("obsidian");
    let skin = find_skin(skin_id).map_err(|msg| Oc { status: 400, msg })?;

    let sheet_id = body
        .get("sheet")
        .and_then(Value::as_str)
        .unwrap_or("chrome_sheet");
    let _recipe = find_sheet_recipe(sheet_id).map_err(|msg| Oc { status: 400, msg })?;

    let layout_id = body
        .get("layout")
        .and_then(Value::as_str)
        .unwrap_or("skybridge-crest");
    let _layout = find_layout(layout_id).map_err(|msg| Oc { status: 400, msg })?;

    let theme_mode = body
        .get("theme_mode")
        .and_then(Value::as_str)
        .unwrap_or("dark");

    let use_teardown_reference = body
        .get("use_teardown_reference")
        .and_then(Value::as_bool)
        .unwrap_or(true);
    let reference_teardown_id = body
        .get("reference_teardown_id")
        .and_then(Value::as_u64);
    let variant_theme = body
        .get("variant_theme")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty());

    let explicit_refs = collect_explicit_ui_refs(body);
    let reference_images = if !explicit_refs.is_empty() {
        explicit_refs
    } else {
        let mut refs = if use_teardown_reference {
            crate::teardown::default_teardown_ui_references(root, reference_teardown_id)
        } else {
            Vec::new()
        };
        if refs.is_empty() {
            refs = project_ui_references(root);
        }
        refs
    };
    let reference_guided = !reference_images.is_empty();
    let variant_mode = if reference_guided {
        "reference_variant"
    } else {
        "clean_sheet"
    };

    let prompt = build_ui_variant_prompt(skin.id, sheet_id, variant_theme, reference_images.len())
        .map_err(|msg| Oc { status: 400, msg })?;
    let default_sheet_rel = format!("art/ui/sheets/{}_{}.png", skin.id, sheet_id);

    let procedural_fallback = body
        .get("procedural_fallback")
        .and_then(Value::as_bool)
        .unwrap_or(false)
        || body
            .get("provider")
            .and_then(Value::as_str)
            .is_some_and(|p| p.eq_ignore_ascii_case("procedural"));
    let allow_dev_placeholder = body
        .get("allow_dev_placeholder")
        .and_then(Value::as_bool)
        .unwrap_or(false)
        || std::env::var("OPENRO_ALLOW_PROCEDURAL_UI_FALLBACK")
            .ok()
            .is_some_and(|v| v == "1" || v.eq_ignore_ascii_case("true"));

    if procedural_fallback && !allow_dev_placeholder {
        return Err(Oc {
            status: 422,
            msg: "procedural_fallback UI sheets/icons are disabled in production (use provider=\"blender_studio_3d\", mode=\"per_icon\", or real AI sheet_path; set allow_dev_placeholder=true only for slicer unit tests)".into(),
        });
    }

    let raw_provider = body
        .get("provider")
        .or_else(|| body.get("adapter_id"))
        .and_then(Value::as_str)
        .unwrap_or("chatgpt-browser-cli");
    let gen_mode = body
        .get("mode")
        .and_then(Value::as_str)
        .map(str::trim)
        .unwrap_or("sheet");

    // owner(2026-12-09): every generated visual in these games needs an
    // attached Pinterest image. These local renderers do not accept one.
    if crate::agent::game_project(root).is_some()
        && (raw_provider.eq_ignore_ascii_case("blender_studio_3d") || procedural_fallback)
    {
        return Err(Oc { status: 400, msg: "This renderer cannot attach the required Pinterest reference. Use a reference-capable image generator for this game.".into() });
    }

    if raw_provider.eq_ignore_ascii_case("blender_studio_3d") {
        return run_blender_studio_ui_icons(root, &skin, layout_id, theme_mode, project_id, body);
    }

    if !procedural_fallback
        && body.get("sheet_path").and_then(Value::as_str).map(str::trim).unwrap_or("").is_empty()
        && gen_mode.eq_ignore_ascii_case("per_icon")
    {
        return run_per_icon_ui_generation(
            root,
            store,
            project_id,
            &skin,
            sheet_id,
            layout_id,
            theme_mode,
            variant_theme,
            raw_provider,
            &reference_images,
            body,
        );
    }

    let (sheet_rel, gen_meta, sheet_source) = if let Some(existing) = body
        .get("sheet_path")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
    {
        let src = body
            .get("sheet_source")
            .and_then(Value::as_str)
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .unwrap_or("sheet_path")
            .to_string();
        (
            existing.to_string(),
            json!({ "source": src, "path": existing }),
            src,
        )
    } else if procedural_fallback {
        let pal = if theme_mode.eq_ignore_ascii_case("light") {
            skin.light.to_json()
        } else {
            skin.dark.to_json()
        };
        let chroma = if sheet_id.eq_ignore_ascii_case("card_borders_sheet") {
            "#00FF00"
        } else {
            skin.chroma_key
        };
        match render_procedural_ui_sheet(
            root,
            sheet_id,
            &default_sheet_rel,
            &pal,
            chroma,
        ) {
            Ok(rendered) => (
                default_sheet_rel.clone(),
                json!({ "source": "procedural_fallback", "master": rendered }),
                "procedural_fallback".to_string(),
            ),
            Err(oc) if oc.status == 500 || oc.status == 503 => {
                // Zero-dependency pure-Rust RGBA PNG fallback when Pillow is absent (e.g. minimal CI sandbox).
                let mut res = generate_rust_fallback_kit(
                    root,
                    &skin,
                    sheet_id,
                    layout_id,
                    theme_mode,
                    &prompt,
                    project_id,
                    body,
                )?;
                if let Some(obj) = res.as_object_mut() {
                    obj.insert("reference_guided".into(), json!(reference_guided));
                    obj.insert("reference_images".into(), json!(reference_images));
                    obj.insert("variant_mode".into(), json!(variant_mode));
                    obj.insert("variant_theme".into(), json!(variant_theme));
                    obj.insert("sheet_source".into(), json!("procedural_fallback"));
                }
                return Ok(res);
            }
            Err(oc) => return Err(oc),
        }
    } else {
        let raw_provider = body
            .get("provider")
            .or_else(|| body.get("adapter_id"))
            .and_then(Value::as_str)
            .unwrap_or("chatgpt-browser-cli");
        let mut gen_body = json!({
            "project": project_id.unwrap_or(""),
            "provider": raw_provider,
            "kind": "ui_sheet",
            "character_art": false,
            "prompt": prompt,
            "out_path": default_sheet_rel,
            "transparent": raw_provider.contains("openai"),
        });
        if !reference_images.is_empty() {
            gen_body["reference_images"] = json!(reference_images);
        }
        if let Some(pin) = body.get("pinterest_ref") {
            gen_body["pinterest_ref"] = pin.clone();
        }
        crate::style_lock::attach(root, &mut gen_body).map_err(|msg| Oc { status: 400, msg })?;

        let data_dir = body
            .get("data_dir")
            .and_then(Value::as_str)
            .map(Path::new)
            .unwrap_or(root);
        let explicit_adapter = body.get("adapter_id").and_then(Value::as_str).or_else(|| {
            let low = raw_provider.to_ascii_lowercase();
            if low == "chatgpt-browser-cli" || low == "chatgpt" {
                None
            } else {
                Some(raw_provider)
            }
        });
        let actx = InvokeCtx {
            data_dir,
            assets_root: data_dir,
            store,
            project_dir: Some(root),
        };
        let gen_res = if let Some(res) = maybe_invoke_override(&actx, "image_gen", explicit_adapter, &gen_body) {
            res.map_err(|msg| Oc { status: 502, msg })?
        } else {
            let mut b = gen_body.clone();
            if raw_provider.eq_ignore_ascii_case("chatgpt-browser-cli") {
                b["provider"] = json!("chatgpt");
            }
            art_generate(store, root, &b)?
        };
        if gen_res.get("ok").and_then(Value::as_bool) != Some(true) {
            return Ok(json!({
                "ok": false,
                "status": gen_res.get("status").cloned().unwrap_or_else(|| json!("failed")),
                "error": gen_res.get("error").cloned().unwrap_or_else(|| json!("UI sheet generation failed")),
                "generation": gen_res,
                "skin": skin.id,
                "sheet": sheet_id,
                "layout": layout_id,
                "prompt": prompt,
                "reference_guided": reference_guided,
                "reference_images": reference_images,
                "variant_mode": variant_mode,
                "variant_theme": variant_theme,
            }));
        }
        let path = gen_res
            .get("path")
            .and_then(Value::as_str)
            .unwrap_or(&default_sheet_rel)
            .to_string();
        let src = if raw_provider.to_ascii_lowercase().contains("chatgpt") {
            "chatgpt".to_string()
        } else {
            raw_provider.to_string()
        };
        (path, json!({ "source": raw_provider, "sheet_source": src, "generation": gen_res }), src)
    };

    let mut slice_body = json!({
        "project": project_id.unwrap_or(""),
        "input": sheet_rel,
        "skin": skin.id,
        "sheet": sheet_id,
        "sheet_source": sheet_source,
    });
    if let Some(out_dir) = body.get("out_dir").and_then(Value::as_str).map(str::trim).filter(|s| !s.is_empty()) {
        slice_body["out_dir"] = json!(out_dir);
    }
    let sliced = slice_ui_sheet(root, &slice_body)?;
    let screen_doc = ui_kit_screen_doc(
        layout_id,
        skin.id,
        Some(theme_mode),
        body.get("slug").and_then(Value::as_str),
    )
    .map_err(|msg| Oc { status: 400, msg })?;

    let saved_screen = if body.get("save_screen").and_then(Value::as_bool) == Some(true) {
        let slug = body
            .get("slug")
            .and_then(Value::as_str)
            .unwrap_or(layout_id);
        let save_res = save_project_screen(root, slug, &json!({ "doc": screen_doc.to_json() }))
            .map_err(|msg| Oc { status: 400, msg })?;
        Some(save_res)
    } else {
        None
    };

    Ok(json!({
        "ok": true,
        "skin": skin.id,
        "sheet": sheet_id,
        "layout": layout_id,
        "theme_mode": theme_mode,
        "prompt": prompt,
        "sheet_path": sheet_rel,
        "reference_guided": reference_guided,
        "reference_images": reference_images,
        "variant_mode": variant_mode,
        "variant_theme": variant_theme,
        "sheet_source": sheet_source,
        "generation": gen_meta,
        "slices_json": sliced.get("slices_json").cloned().unwrap_or(Value::Null),
        "sliced_count": sliced.get("sliced_count").cloned().unwrap_or(json!(0)),
        "nine_slice_count": sliced.get("nine_slice_count").cloned().unwrap_or(json!(0)),
        "sliced": sliced.get("sliced").cloned().unwrap_or_else(|| json!([])),
        "screen_doc": screen_doc.to_json(),
        "saved_screen": saved_screen,
    }))
}

fn png_crc32(data: &[u8]) -> u32 {
    let mut crc = 0xFFFF_FFFFu32;
    for &b in data {
        crc ^= u32::from(b);
        for _ in 0..8 {
            let mask = (crc & 1).wrapping_neg();
            crc = (crc >> 1) ^ (0xEDB8_8320 & mask);
        }
    }
    !crc
}

fn png_chunk(out: &mut Vec<u8>, tag: &[u8; 4], body: &[u8]) {
    out.extend_from_slice(&(body.len() as u32).to_be_bytes());
    out.extend_from_slice(tag);
    out.extend_from_slice(body);
    let mut crc_buf = Vec::with_capacity(4 + body.len());
    crc_buf.extend_from_slice(tag);
    crc_buf.extend_from_slice(body);
    out.extend_from_slice(&png_crc32(&crc_buf).to_be_bytes());
}

fn encode_rgba_png(w: u32, h: u32, rgba: &[u8]) -> Result<Vec<u8>, Oc> {
    use flate2::{write::ZlibEncoder, Compression};
    use std::io::Write;
    let mut raw = Vec::with_capacity((w as usize * 4 + 1) * h as usize);
    for y in 0..h as usize {
        raw.push(0);
        let row_start = y * w as usize * 4;
        raw.extend_from_slice(&rgba[row_start..row_start + w as usize * 4]);
    }
    let mut enc = ZlibEncoder::new(Vec::new(), Compression::default());
    enc.write_all(&raw)
        .and_then(|_| enc.finish())
        .map_err(|e| Oc { status: 500, msg: format!("compress png: {e}") })
        .map(|idat| {
            let mut png = Vec::with_capacity(64 + idat.len());
            png.extend_from_slice(&[137, 80, 78, 71, 13, 10, 26, 10]);
            let mut ihdr = [0u8; 13];
            ihdr[0..4].copy_from_slice(&w.to_be_bytes());
            ihdr[4..8].copy_from_slice(&h.to_be_bytes());
            ihdr[8] = 8;
            ihdr[9] = 6; // RGBA
            png_chunk(&mut png, b"IHDR", &ihdr);
            png_chunk(&mut png, b"IDAT", &idat);
            png_chunk(&mut png, b"IEND", &[]);
            png
        })
}

fn generate_rust_fallback_kit(
    root: &Path,
    skin: &UiSkinSpec,
    sheet_id: &str,
    layout_id: &str,
    theme_mode: &str,
    prompt: &str,
    project_id: Option<&str>,
    body: &Value,
) -> Result<Value, Oc> {
    let recipe = find_sheet_recipe(sheet_id).map_err(|msg| Oc { status: 400, msg })?;
    let tok = if theme_mode.eq_ignore_ascii_case("light") {
        &skin.light
    } else {
        &skin.dark
    };
    let fill = parse_hex_rgb(tok.surface_elevated).unwrap_or([20, 25, 38]);
    let rim = parse_hex_rgb(tok.rim).unwrap_or([56, 189, 248]);
    let accent = parse_hex_rgb(tok.accent).unwrap_or([56, 189, 248]);

    let mut out_items = Vec::with_capacity(recipe.items.len());
    let mut nine_slice_count = 0usize;
    let slices_rel = "art/ui/slices.json";

    for (idx, item) in recipe.items.iter().enumerate() {
        let w = item.target_size[0].min(256);
        let h = item.target_size[1].min(256);
        let mut rgba = vec![0u8; (w * h * 4) as usize];
        let pad = 6u32;
        let rim_w = 4u32;
        let base_col = if item.name.contains("primary") || item.name.contains("fill") || idx % 3 == 0 {
            accent
        } else {
            fill
        };
        for y in pad..(h - pad) {
            for x in pad..(w - pad) {
                let in_hollow = item.cutout_interior
                    && x >= pad + 18
                    && x < w - pad - 18
                    && y >= pad + 18
                    && y < h - pad - 18;
                if in_hollow {
                    continue;
                }
                let is_border = x < pad + rim_w
                    || x >= w - pad - rim_w
                    || y < pad + rim_w
                    || y >= h - pad - rim_w;
                let rgb = if is_border { rim } else { base_col };
                let off = ((y * w + x) * 4) as usize;
                rgba[off] = rgb[0];
                rgba[off + 1] = rgb[1];
                rgba[off + 2] = rgb[2];
                rgba[off + 3] = 255;
            }
        }
        if let (true, Some(glyph)) = (w == h, crate::asset_library::glossy_glyph_for_name(item.name)) {
            let (_, _, px) = crate::asset_library::render_glossy_icon_rgba(glyph, "auto", w);
            rgba = px.iter().flatten().copied().collect();
        }
        let png_bytes = encode_rgba_png(w, h, &rgba)?;
        let rel = if sheet_id.eq_ignore_ascii_case("card_borders_sheet") {
            format!("art/ui/card-borders/{}.png", item.name)
        } else {
            format!("art/ui/{}/{}.png", skin.id, item.name)
        };
        let abs = safe_rel(root, &rel)?;
        if let Some(p) = abs.parent() {
            std::fs::create_dir_all(p).map_err(|e| Oc { status: 500, msg: format!("mkdir: {e}") })?;
        }
        std::fs::write(&abs, &png_bytes).map_err(|e| Oc { status: 500, msg: format!("write {rel}: {e}") })?;
        let slice = if item.is_9slice {
            let sl = [
                (pad + rim_w + 8) as i64,
                (pad + rim_w + 8) as i64,
                (w - pad - rim_w - 8) as i64,
                (h - pad - rim_w - 8) as i64,
            ];
            update_slices_json(root, slices_rel, &rel, &sl, u64::from(w), u64::from(h), Some("procedural_fallback"))?;
            nine_slice_count += 1;
            json!(sl)
        } else {
            Value::Null
        };
        let sha = sha256_hex(&png_bytes);
        let _ = append_art_log(
            root,
            &json!({
                "at": now_iso(),
                "action": "slice_ui_sheet",
                "skin": skin.id,
                "path": rel,
                "width": w,
                "height": h,
                "bytes": png_bytes.len(),
                "sha256": sha,
                "has_alpha": true,
                "slice": slice,
            }),
        );
        out_items.push(json!({
            "name": item.name,
            "path": rel,
            "width": w,
            "height": h,
            "bytes": png_bytes.len(),
            "sha256": sha,
            "has_alpha": true,
            "is_9slice": item.is_9slice,
            "slice": slice,
        }));
    }

    let screen_doc = ui_kit_screen_doc(
        layout_id,
        skin.id,
        Some(theme_mode),
        body.get("slug").and_then(Value::as_str),
    )
    .map_err(|msg| Oc { status: 400, msg })?;
    let saved_screen = if body.get("save_screen").and_then(Value::as_bool) == Some(true) {
        let slug = body.get("slug").and_then(Value::as_str).unwrap_or(layout_id);
        Some(
            save_project_screen(root, slug, &json!({ "doc": screen_doc.to_json() }))
                .map_err(|msg| Oc { status: 400, msg })?,
        )
    } else {
        None
    };

    Ok(json!({
        "ok": true,
        "skin": skin.id,
        "sheet": sheet_id,
        "layout": layout_id,
        "theme_mode": theme_mode,
        "prompt": prompt,
        "sheet_path": format!("art/ui/sheets/{}_{}.png", skin.id, sheet_id),
        "sheet_source": "procedural_fallback",
        "generation": { "source": "procedural_fallback", "project_id": project_id },
        "slices_json": if nine_slice_count > 0 { json!(slices_rel) } else { Value::Null },
        "sliced_count": out_items.len(),
        "nine_slice_count": nine_slice_count,
        "sliced": out_items,
        "screen_doc": screen_doc.to_json(),
        "saved_screen": saved_screen,
    }))
}

fn resolve_ui_icon_studio_script(root: &Path) -> Result<std::path::PathBuf, Oc> {
    let manifest_cand = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("src/bin/ui_icon_studio.py");
    if manifest_cand.is_file() {
        return Ok(manifest_cand);
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(parent) = exe.parent() {
            for rel in ["ui_icon_studio.py", "src/bin/ui_icon_studio.py", "../../src/bin/ui_icon_studio.py"] {
                let cand = parent.join(rel);
                if cand.is_file() {
                    return Ok(cand);
                }
            }
        }
    }
    let staged = root.join("build/ui_icon_studio.py");
    if let Some(parent) = staged.parent() {
        let _ = std::fs::create_dir_all(parent);
    }
    std::fs::write(&staged, include_str!("bin/ui_icon_studio.py").as_bytes())
        .map_err(|e| Oc { status: 500, msg: format!("stage ui_icon_studio.py: {e}") })?;
    Ok(staged)
}

fn run_blender_studio_ui_icons(
    root: &Path,
    skin: &UiSkinSpec,
    layout_id: &str,
    theme_mode: &str,
    project_id: Option<&str>,
    body: &Value,
) -> Result<Value, Oc> {
    let blender = std::env::var_os("OPENRO_BLENDER_BIN")
        .filter(|v| !v.is_empty())
        .map(std::path::PathBuf::from)
        .unwrap_or_else(|| std::path::PathBuf::from("/usr/bin/blender"));
    if !blender.is_file() {
        return Err(Oc {
            status: 503,
            msg: format!("Blender binary not found at {}", blender.display()),
        });
    }
    let script = resolve_ui_icon_studio_script(root)?;
    let out_rel = format!("art/ui/{}", skin.id);
    let out_abs = safe_rel(root, &out_rel)?;
    std::fs::create_dir_all(&out_abs)
        .map_err(|e| Oc { status: 500, msg: format!("create {out_rel}: {e}") })?;

    let normalize_studio_icon = |raw: &str| -> String {
        let low = raw.trim().to_ascii_lowercase();
        match low.as_str() {
            "all" | "corner_bracket" | "header_crest" | "close_orb" | "rarity_sunburst" => low,
            "diamond" | "gem" => "icon_gem".to_string(),
            "pets" | "pet" | "summon" => "icon_summon".to_string(),
            "settings" => "icon_gear".to_string(),
            "bag" | "inventory" => "icon_backpack".to_string(),
            _ if low.starts_with("icon_") => low,
            _ => format!("icon_{low}"),
        }
    };
    let icons_arg = body
        .get("icons")
        .and_then(|v| {
            v.as_str()
                .map(|s| {
                    s.split(',')
                        .map(normalize_studio_icon)
                        .filter(|p| !p.is_empty())
                        .collect::<Vec<_>>()
                        .join(",")
                })
                .or_else(|| {
                    v.as_array().map(|arr| {
                        arr.iter()
                            .filter_map(Value::as_str)
                            .map(normalize_studio_icon)
                            .filter(|p| !p.is_empty())
                            .collect::<Vec<_>>()
                            .join(",")
                    })
                })
        })
        .filter(|s| !s.trim().is_empty())
        .unwrap_or_else(|| "all".to_string());
    let size = body
        .get("size")
        .and_then(Value::as_u64)
        .unwrap_or(512)
        .clamp(128, 1024);

    let out = crate::spawn::host(&blender)
        .arg("--background")
        .arg("--python")
        .arg(&script)
        .arg("--")
        .arg("--out-dir")
        .arg(&out_abs)
        .arg("--skin")
        .arg(skin.id)
        .arg("--icons")
        .arg(&icons_arg)
        .arg("--size")
        .arg(size.to_string())
        .output()
        .map_err(|e| Oc { status: 500, msg: format!("launch blender studio icons: {e}") })?;

    if !out.status.success() {
        return Err(Oc {
            status: 500,
            msg: format!(
                "ui_icon_studio.py failed (exit {:?}): {} {}",
                out.status.code(),
                String::from_utf8_lossy(&out.stdout).trim(),
                String::from_utf8_lossy(&out.stderr).trim()
            ),
        });
    }

    let slices_rel = "art/ui/slices.json";
    let local_slices_path = out_abs.join("slices.json");
    let mut rendered_items: Vec<Value> = Vec::new();
    let mut merged_doc = std::fs::read_to_string(root.join(slices_rel))
        .ok()
        .and_then(|s| serde_json::from_str::<Value>(&s).ok())
        .filter(|v| v.is_object())
        .unwrap_or_else(|| json!({}));
    if let Some(m) = merged_doc.as_object_mut() {
        m.insert("sheet_source".into(), json!("blender_studio_3d"));
    }

    if let Ok(raw_local) = std::fs::read_to_string(&local_slices_path) {
        if let Ok(local_val) = serde_json::from_str::<Value>(&raw_local) {
            if let Some(obj) = local_val.as_object() {
                for (k, v) in obj {
                    if k == "sheet_source" || k == "version" {
                        continue;
                    }
                    if v.is_object() {
                        let mut entry = v.clone();
                        if let Some(eo) = entry.as_object_mut() {
                            eo.insert("sheet_source".into(), json!("blender_studio_3d"));
                        }
                        let merged_key = if k.contains('/') {
                            k.clone()
                        } else {
                            format!("{}/{k}", skin.id)
                        };
                        if let Some(m) = merged_doc.as_object_mut() {
                            m.insert(merged_key, entry.clone());
                        }
                        rendered_items.push(entry);
                    }
                }
            }
        }
    }
    let slices_abs = safe_rel(root, slices_rel)?;
    if let Some(parent) = slices_abs.parent() {
        let _ = std::fs::create_dir_all(parent);
    }
    std::fs::write(
        &slices_abs,
        serde_json::to_string_pretty(&merged_doc).unwrap_or_else(|_| "{}".into()) + "\n",
    )
    .map_err(|e| Oc { status: 500, msg: format!("write {slices_rel}: {e}") })?;

    let screen_doc = ui_kit_screen_doc(
        layout_id,
        skin.id,
        Some(theme_mode),
        body.get("slug").and_then(Value::as_str),
    )
    .map_err(|msg| Oc { status: 400, msg })?;

    Ok(json!({
        "ok": true,
        "provider": "blender_studio_3d",
        "sheet_source": "blender_studio_3d",
        "skin": skin.id,
        "layout": layout_id,
        "theme_mode": theme_mode,
        "out_dir": out_rel,
        "slices_json": slices_rel,
        "sliced_count": rendered_items.len(),
        "sliced": rendered_items,
        "generation": { "source": "blender_studio_3d", "project_id": project_id },
        "screen_doc": screen_doc.to_json(),
    }))
}

#[allow(clippy::too_many_arguments)]
fn run_per_icon_ui_generation(
    root: &Path,
    store: &SecretStore,
    project_id: Option<&str>,
    skin: &UiSkinSpec,
    sheet_id: &str,
    layout_id: &str,
    theme_mode: &str,
    variant_theme: Option<&str>,
    raw_provider: &str,
    reference_images: &[String],
    body: &Value,
) -> Result<Value, Oc> {
    let recipe = find_sheet_recipe(sheet_id).map_err(|msg| Oc { status: 400, msg })?;
    let requested_icons: Vec<String> = body
        .get("icons")
        .and_then(|v| {
            v.as_array().map(|arr| {
                arr.iter()
                    .filter_map(Value::as_str)
                    .map(|s| s.trim().to_string())
                    .filter(|s| !s.is_empty())
                    .collect::<Vec<_>>()
            })
        })
        .filter(|v| !v.is_empty())
        .unwrap_or_else(|| recipe.items.iter().map(|it| it.name.to_string()).collect());

    let data_dir = body
        .get("data_dir")
        .and_then(Value::as_str)
        .map(Path::new)
        .unwrap_or(root);
    let explicit_adapter = body.get("adapter_id").and_then(Value::as_str).or_else(|| {
        let low = raw_provider.to_ascii_lowercase();
        if low == "chatgpt-browser-cli" || low == "chatgpt" {
            None
        } else {
            Some(raw_provider)
        }
    });
    let actx = InvokeCtx {
        data_dir,
        assets_root: data_dir,
        store,
        project_dir: Some(root),
    };
    let sheet_source = if raw_provider.to_ascii_lowercase().contains("chatgpt") {
        "chatgpt".to_string()
    } else {
        raw_provider.to_string()
    };

    let slices_rel = "art/ui/slices.json";
    let slices_abs = safe_rel(root, slices_rel)?;
    let mut slices_doc = std::fs::read_to_string(&slices_abs)
        .ok()
        .and_then(|s| serde_json::from_str::<Value>(&s).ok())
        .filter(|v| v.is_object())
        .unwrap_or_else(|| json!({}));
    if let Some(m) = slices_doc.as_object_mut() {
        m.insert("sheet_source".into(), json!(sheet_source));
        m.insert("mode".into(), json!("per_icon"));
    }

    let mut gen_icon = |icon_name: &str, extra: &str| -> Result<Vec<u8>, String> {
        let mut prompt = build_single_icon_prompt_for(skin.id, icon_name, variant_theme, !reference_images.is_empty() || !crate::style_lock::refs(root).is_empty())?;
        if !reference_images.is_empty() {
            prompt.push(' ');
            prompt.push_str(REF_STYLE_INSTRUCTION);
        }
        if !extra.is_empty() {
            prompt.push(' ');
            prompt.push_str(extra);
        }
        let out_rel = format!("art/ui/{}/{icon_name}.png", skin.id);
        let mut gen_body = json!({
            "project": project_id.unwrap_or(""),
            "provider": raw_provider,
            "kind": "ui_icon",
            "character_art": false,
            "size": "512x512",
            "prompt": prompt,
            "out_path": out_rel,
            "transparent": true,
        });
        if !reference_images.is_empty() {
            gen_body["reference_images"] = json!(reference_images);
        }
        if let Some(pin) = body.get("pinterest_ref") {
            gen_body["pinterest_ref"] = pin.clone();
        }
        crate::style_lock::attach(root, &mut gen_body)?;
        let gen_res = if let Some(res) = maybe_invoke_override(&actx, "image_gen", explicit_adapter, &gen_body) {
            res?
        } else {
            let mut b = gen_body.clone();
            if raw_provider.eq_ignore_ascii_case("chatgpt-browser-cli") {
                b["provider"] = json!("chatgpt");
            }
            art_generate(store, root, &b).map_err(|e| e.msg)?
        };
        if gen_res.get("ok").and_then(Value::as_bool) != Some(true) {
            return Err(gen_res.to_string());
        }
        let path = safe_rel(root, &out_rel).map_err(|e| e.msg)?;
        let bytes = std::fs::read(&path).map_err(|e| format!("read {out_rel}: {e}"))?;
        // Providers like ChatGPT cannot return alpha: key the flat background out from the edges.
        let bytes = cutout_flat_background(&bytes).unwrap_or(bytes);
        std::fs::write(&path, &bytes).map_err(|e| format!("write {out_rel}: {e}"))?;
        // Adapter routes may not leave a generation record; write one so the icon counts as image-generated.
        let meta = path.with_extension("meta.json");
        if !meta.exists() {
            let rec = json!({"status": "generated", "provider": raw_provider, "source": "image_gen_adapter", "kind": "ui_icon", "reference_images": gen_body["reference_images"]});
            let _ = std::fs::write(&meta, rec.to_string());
        }
        Ok(bytes)
    };

    let mut pngs: Vec<(String, Vec<u8>)> = Vec::new();
    for icon_name in &requested_icons {
        match gen_icon(icon_name, "") {
            Ok(bytes) => {
                pngs.push((icon_name.clone(), bytes));
                refresh_set_anchors(root, skin.id, &pngs);
            }
            Err(e) => {
                let limit = ["limit", "quota", "too many"].iter().any(|w| e.to_ascii_lowercase().contains(w));
                return Ok(json!({
                    "ok": false,
                    "mode": "per_icon",
                    "failed_icon": icon_name,
                    "generation": {"ok": false, "error": e},
                    "image_limit": limit,
                    "advice": if limit { "The image limit was hit. Do NOT substitute Blender or procedural icons: they are placeholders and block finishing. Wait for the limit to reset and run ui_kit_generate per_icon again (the icons already made stay as the style anchors)." } else { "" },
                }));
            }
        }
    }

    let polish = polish_icon_set(&mut pngs, POLISH_MAX_ROUNDS, &mut gen_icon);
    refresh_set_anchors(root, skin.id, &pngs);

    let mut generated = Vec::new();
    for icon_name in &requested_icons {
        let out_rel = format!("art/ui/{}/{icon_name}.png", skin.id);
        let entry = json!({
            "path": out_rel,
            "width": 512,
            "height": 512,
            "sheet_source": sheet_source,
            "mode": "per_icon",
        });
        if let Some(m) = slices_doc.as_object_mut() {
            m.insert(format!("{}/{icon_name}", skin.id), entry.clone());
        }
        generated.push(entry);
    }

    if let Some(parent) = slices_abs.parent() {
        let _ = std::fs::create_dir_all(parent);
    }
    std::fs::write(
        &slices_abs,
        serde_json::to_string_pretty(&slices_doc).unwrap_or_else(|_| "{}".into()) + "\n",
    )
    .map_err(|e| Oc { status: 500, msg: format!("write {slices_rel}: {e}") })?;

    let screen_doc = ui_kit_screen_doc(
        layout_id,
        skin.id,
        Some(theme_mode),
        body.get("slug").and_then(Value::as_str),
    )
    .map_err(|msg| Oc { status: 400, msg })?;

    Ok(json!({
        "ok": true,
        "mode": "per_icon",
        "skin": skin.id,
        "sheet": sheet_id,
        "sheet_source": sheet_source,
        "slices_json": slices_rel,
        "sliced_count": generated.len(),
        "sliced": generated,
        "polish": polish,
        "references_used": reference_images,
        "warnings": if reference_images.is_empty() { json!(["No reference images: icons were generated from the text prompt only. Save icons/UI from top Roblox games in .openro/visual_refs/ui/ (research_roblox_game, teardown_game) and regenerate."]) } else { json!([]) },
        "screen_doc": screen_doc.to_json(),
    }))
}

/// If the PNG has an opaque flat background (corners all the same colour), make it transparent by
/// flood-filling from the border, so interior pixels of the same hue survive. None = already
/// transparent, no flat background, or not decodable.
pub fn cutout_flat_background(png: &[u8]) -> Option<Vec<u8>> {
    let (w, h, _, mut px) = crate::image_ops::decode_png_rgba_pure(png).ok()?;
    let (w, h) = (w as usize, h as usize);
    if w < 8 || h < 8 {
        return None;
    }
    let corners = [px[0], px[w - 1], px[(h - 1) * w], px[h * w - 1]];
    if corners.iter().any(|c| c[3] < 250) {
        return None;
    }
    let bg = corners[0];
    let dist = |p: [u8; 4]| -> f32 { (0..3).map(|k| (p[k] as f32 - bg[k] as f32).powi(2)).sum::<f32>().sqrt() };
    if corners.iter().any(|c| dist(*c) > 40.0) {
        return None;
    }
    let tol = 70.0;
    let mut gone = vec![false; w * h];
    let mut stack: Vec<usize> = (0..w).chain((1..h).map(|y| y * w)).chain((1..h).map(|y| y * w + w - 1)).chain((0..w).map(|x| (h - 1) * w + x)).collect();
    while let Some(i) = stack.pop() {
        if gone[i] || dist(px[i]) > tol {
            continue;
        }
        gone[i] = true;
        let (x, y) = (i % w, i / w);
        if x > 0 { stack.push(i - 1); }
        if x + 1 < w { stack.push(i + 1); }
        if y > 0 { stack.push(i - w); }
        if y + 1 < h { stack.push(i + w); }
    }
    let removed = gone.iter().filter(|g| **g).count();
    if removed < w * h / 20 {
        return None;
    }
    // Enclosed holes (inside handles, rings, gaps) that the edge fill cannot reach.
    // On colored chroma keys (#00FF00/#FF00FF), near-exact holes >= 6 px erase cleanly.
    // On pure #000000 black ACX sheets, only wide pure-black enclosed pockets (>= 120 px and
    // bbox >= 8x8) are cleared so internal black manga ink creases stay untouched.
    let is_black_bg = bg[0] <= 18 && bg[1] <= 18 && bg[2] <= 18;
    let tight = if is_black_bg { 12.0 } else { 35.0 };
    let min_hole = if is_black_bg { 120usize } else { 6usize };
    let mut seen = vec![false; w * h];
    for start in 0..w * h {
        if gone[start] || seen[start] || dist(px[start]) > tight {
            continue;
        }
        let (mut comp, mut st) = (Vec::new(), vec![start]);
        let (mut min_x, mut max_x, mut min_y, mut max_y) = (w, 0usize, h, 0usize);
        seen[start] = true;
        while let Some(i) = st.pop() {
            comp.push(i);
            let (x, y) = (i % w, i / w);
            min_x = min_x.min(x);
            max_x = max_x.max(x);
            min_y = min_y.min(y);
            max_y = max_y.max(y);
            let mut nb = Vec::with_capacity(4);
            if x > 0 { nb.push(i - 1); }
            if x + 1 < w { nb.push(i + 1); }
            if y > 0 { nb.push(i - w); }
            if y + 1 < h { nb.push(i + w); }
            for j in nb {
                if !seen[j] && !gone[j] && dist(px[j]) <= tight {
                    seen[j] = true;
                    st.push(j);
                }
            }
        }
        let spans_wide = !is_black_bg || (max_x - min_x + 1 >= 8 && max_y - min_y + 1 >= 8);
        if comp.len() >= min_hole && spans_wide {
            for i in comp { gone[i] = true; }
        }
    }
    // Soften the fringe: pixels touching the removed area fade by their closeness to the key colour.
    let snapshot = gone.clone();
    for y in 0..h {
        for x in 0..w {
            let i = y * w + x;
            if snapshot[i] {
                px[i] = [px[i][0], px[i][1], px[i][2], 0];
            } else if (x > 0 && snapshot[i - 1]) || (x + 1 < w && snapshot[i + 1]) || (y > 0 && snapshot[i - w]) || (y + 1 < h && snapshot[i + w]) {
                let a = ((dist(px[i]) - 20.0) / (tol + 40.0 - 20.0)).clamp(0.0, 1.0);
                px[i][3] = (a * 255.0) as u8;
            }
        }
    }
    // 8-pass RGB alpha-bleed into transparent edge pixels so bilinear scaling never fringes with chroma/black halos.
    let mut valid: Vec<bool> = px.iter().map(|c| c[3] > 16).collect();
    for _ in 0..8 {
        if valid.iter().all(|&v| v) {
            break;
        }
        let mut next_valid = valid.clone();
        let src = px.clone();
        for y in 0..h {
            for x in 0..w {
                let i = y * w + x;
                if valid[i] {
                    continue;
                }
                let (mut sr, mut sg, mut sb, mut cnt) = (0u32, 0u32, 0u32, 0u32);
                for dy in -1isize..=1 {
                    for dx in -1isize..=1 {
                        if dx == 0 && dy == 0 {
                            continue;
                        }
                        let (nx, ny) = (x as isize + dx, y as isize + dy);
                        if nx >= 0 && nx < w as isize && ny >= 0 && ny < h as isize {
                            let ni = ny as usize * w + nx as usize;
                            if valid[ni] {
                                sr += src[ni][0] as u32;
                                sg += src[ni][1] as u32;
                                sb += src[ni][2] as u32;
                                cnt += 1;
                            }
                        }
                    }
                }
                if cnt > 0 {
                    px[i][0] = (sr / cnt) as u8;
                    px[i][1] = (sg / cnt) as u8;
                    px[i][2] = (sb / cnt) as u8;
                    next_valid[i] = true;
                }
            }
        }
        if next_valid == valid {
            break;
        }
        valid = next_valid;
    }
    encode_rgba_png(w as u32, h as u32, &px.concat()).ok()
}

/// Composite a transparent style-locked icon RGBA PNG into a 512x512 Dark ACX Obsidian (`#0B0C11`)
/// Store GamePass badge with a subtle radial semantic glow tinted by `accent_hex` (`~77%` fill so it
/// fits cleanly inside both square storefront cards and Roblox's circular GamePass crop).
pub fn compose_acx_store_badge(icon_rgba_png: &[u8], accent_hex: &str) -> Result<Vec<u8>, String> {
    let accent = parse_hex_rgb(accent_hex)
        .ok_or_else(|| format!("invalid hex accent color '{accent_hex}'"))?;
    let (w, h, _, px) = crate::image_ops::decode_png_rgba_pure(icon_rgba_png)
        .map_err(|e| format!("decode icon PNG failed: {e}"))?;
    let (w, h) = (w as usize, h as usize);
    if w == 0 || h == 0 {
        return Err("empty icon dimensions".to_string());
    }

    let (mut min_x, mut max_x, mut min_y, mut max_y) = (w, 0usize, h, 0usize);
    let mut found = false;
    for y in 0..h {
        for x in 0..w {
            if px[y * w + x][3] > 16 {
                found = true;
                min_x = min_x.min(x);
                max_x = max_x.max(x);
                min_y = min_y.min(y);
                max_y = max_y.max(y);
            }
        }
    }
    let (bx0, bx1, by0, by1) = if found {
        (min_x, max_x + 1, min_y, max_y + 1)
    } else {
        (0, w, 0, h)
    };
    let cw = (bx1 - bx0).max(1);
    let ch = (by1 - by0).max(1);

    const OUT_SZ: usize = 512;
    const TARGET_ICON_PX: f64 = 396.0;
    let scale = (TARGET_ICON_PX / cw as f64).min(TARGET_ICON_PX / ch as f64);
    let nw = ((cw as f64 * scale).round() as usize).clamp(1, OUT_SZ);
    let nh = ((ch as f64 * scale).round() as usize).clamp(1, OUT_SZ);
    let ox = (OUT_SZ - nw) / 2;
    let oy = (OUT_SZ - nh) / 2;

    let mut out = vec![[0u8; 4]; OUT_SZ * OUT_SZ];
    let center = (OUT_SZ as f64 - 1.0) * 0.5;
    let half = OUT_SZ as f64 * 0.5;
    for y in 0..OUT_SZ {
        for x in 0..OUT_SZ {
            let dist = ((x as f64 - center).powi(2) + (y as f64 - center).powi(2)).sqrt() / half;
            let glow_inner = (-((dist * dist) / (0.46 * 0.46))).exp() * 0.34;
            let glow_halo = (-(((dist - 0.55).powi(2)) / (0.28 * 0.28))).exp() * 0.08;
            let vig = (1.0 - (dist - 0.72).clamp(0.0, 1.0) * 0.35).clamp(0.72, 1.0);
            let g = glow_inner + glow_halo;
            let r = ((11.0 + accent[0] as f64 * g) * vig).clamp(0.0, 255.0);
            let gr = ((12.0 + accent[1] as f64 * g) * vig).clamp(0.0, 255.0);
            let b = ((17.0 + accent[2] as f64 * g) * vig).clamp(0.0, 255.0);
            out[y * OUT_SZ + x] = [r as u8, gr as u8, b as u8, 255];
        }
    }

    // Premultiplied bilinear sample from cropped icon bounding box
    for dy in 0..nh {
        let sy = by0 as f64 + ((dy as f64 + 0.5) * ch as f64 / nh as f64) - 0.5;
        let y0 = sy.floor().clamp(0.0, (h - 1) as f64) as usize;
        let y1 = (y0 + 1).min(h - 1);
        let fy = (sy - y0 as f64).clamp(0.0, 1.0);
        for dx in 0..nw {
            let sx = bx0 as f64 + ((dx as f64 + 0.5) * cw as f64 / nw as f64) - 0.5;
            let x0 = sx.floor().clamp(0.0, (w - 1) as f64) as usize;
            let x1 = (x0 + 1).min(w - 1);
            let fx = (sx - x0 as f64).clamp(0.0, 1.0);

            let c00 = px[y0 * w + x0];
            let c10 = px[y0 * w + x1];
            let c01 = px[y1 * w + x0];
            let c11 = px[y1 * w + x1];
            let w00 = (1.0 - fx) * (1.0 - fy);
            let w10 = fx * (1.0 - fy);
            let w01 = (1.0 - fx) * fy;
            let w11 = fx * fy;

            let sample_a = |c: [u8; 4]| c[3] as f64 / 255.0;
            let a = (w00 * sample_a(c00) + w10 * sample_a(c10) + w01 * sample_a(c01) + w11 * sample_a(c11))
                .clamp(0.0, 1.0);
            if a <= 0.001 {
                continue;
            }
            let pr = w00 * c00[0] as f64 * sample_a(c00)
                + w10 * c10[0] as f64 * sample_a(c10)
                + w01 * c01[0] as f64 * sample_a(c01)
                + w11 * c11[0] as f64 * sample_a(c11);
            let pg = w00 * c00[1] as f64 * sample_a(c00)
                + w10 * c10[1] as f64 * sample_a(c10)
                + w01 * c01[1] as f64 * sample_a(c01)
                + w11 * c11[1] as f64 * sample_a(c11);
            let pb = w00 * c00[2] as f64 * sample_a(c00)
                + w10 * c10[2] as f64 * sample_a(c10)
                + w01 * c01[2] as f64 * sample_a(c01)
                + w11 * c11[2] as f64 * sample_a(c11);

            let dst = &mut out[(oy + dy) * OUT_SZ + (ox + dx)];
            dst[0] = (pr + dst[0] as f64 * (1.0 - a)).clamp(0.0, 255.0) as u8;
            dst[1] = (pg + dst[1] as f64 * (1.0 - a)).clamp(0.0, 255.0) as u8;
            dst[2] = (pb + dst[2] as f64 * (1.0 - a)).clamp(0.0, 255.0) as u8;
            dst[3] = 255;
        }
    }

    encode_rgba_png(OUT_SZ as u32, OUT_SZ as u32, &out.concat())
        .map_err(|e| format!("encode store badge failed: {}", e.msg))
}

/// Extra regenerate rounds after the first pass. Icons are always image-generated (with the
/// reference images attached); a set that still fails is reported as unpassed, never swapped for procedural art.
const POLISH_MAX_ROUNDS: u32 = 4;

/// Turn audit defect strings (optionally `name: ` prefixed) into one targeted-fix sentence for the image prompt.
pub fn defect_hints_to_prompt(defects: &[String]) -> String {
    let mut fixes: Vec<String> = Vec::new();
    for d in defects {
        let low = d.to_ascii_lowercase();
        let fix = if let Some(i) = low.find("samey with ") {
            let other = d[i + 11..].trim();
            format!("completely different silhouette from the '{other}' icon, not a rounded square plate")
        } else if low.contains("look alike") || low.contains("same backing") {
            "completely different silhouette and colour story, not a rounded square plate".into()
        } else if low.contains("tiny") || low.contains("only 1") {
            "subject too small, fill 80% of the frame".into()
        } else if low.contains("clipped") {
            "keep an 8-10% transparent margin, nothing clipped".into()
        } else if low.contains("off-centre") {
            "centre the subject".into()
        } else if low.contains("flat") {
            "flat, add 3-tone shading, specular glint, dark outline".into()
        } else if low.contains("grey") || low.contains("muddy") {
            "vivid saturated palette with a second accent hue".into()
        } else if low.contains("blank blob") {
            "add rim light and 2-3 distinct features".into()
        } else if low.contains("noisy") {
            "simplify into bold shapes".into()
        } else if low.contains("downscal") || low.contains("thin or sparse") {
            "bolder chunkier shapes with a clear silhouette".into()
        } else if low.contains("disappears") {
            "thick dark outline and a light rim".into()
        } else {
            continue;
        };
        if !fixes.contains(&fix) {
            fixes.push(fix);
        }
    }
    if fixes.is_empty() {
        String::new()
    } else {
        format!("Targeted fixes: {}.", fixes.join("; "))
    }
}

/// The first icon that passes becomes the set's style anchor; with the 2 best others it is added to
/// the style lock, so every later icon, retry, game pass and UI asset is generated next to them.
fn refresh_set_anchors(root: &Path, skin_id: &str, pngs: &[(String, Vec<u8>)]) {
    let audit = audit_pngs(pngs);
    let scored: Vec<(String, u64)> = audit["per_icon"]
        .as_array()
        .into_iter()
        .flatten()
        .filter_map(|p| Some((p["name"].as_str()?.to_string(), p["score"].as_u64()?)))
        .collect();
    let Some(anchor) = scored.iter().find(|(_, s)| *s >= 7).map(|(n, _)| n.clone()) else { return };
    let mut best: Vec<&(String, u64)> = scored.iter().filter(|(n, s)| *n != anchor && *s >= 7).collect();
    best.sort_by(|a, b| b.1.cmp(&a.1));
    let rel = |n: &str| format!("art/ui/{skin_id}/{n}.png");
    let mut anchors = vec![rel(&anchor)];
    anchors.extend(best.iter().take(2).map(|(n, _)| rel(n)));
    crate::style_lock::set_anchors(root, &anchors);
}

fn audit_pngs(pngs: &[(String, Vec<u8>)]) -> Value {
    let icons: Vec<crate::icon_quality::IconImg> = pngs
        .iter()
        .filter_map(|(name, bytes)| {
            let (w, h, _, rgba) = crate::image_ops::decode_png_rgba_pure(bytes).ok()?;
            Some(crate::icon_quality::IconImg { name: name.clone(), w, h, rgba })
        })
        .collect();
    crate::icon_quality::audit(&icons)
}

/// Audit the in-progress icon set, regenerate flagged icons (at most `max_rounds` times) with
/// targeted defect hints (references stay attached inside `gen`). `pngs` is updated in place;
/// returns `{rounds, regenerated, unpassed, passed, final_audit_score}`.
fn polish_icon_set(
    pngs: &mut [(String, Vec<u8>)],
    max_rounds: u32,
    gen: &mut dyn FnMut(&str, &str) -> Result<Vec<u8>, String>,
) -> Value {
    let mut regenerated: Vec<String> = Vec::new();
    let mut rounds = 0;
    let mut audit = audit_pngs(pngs);
    // Audit `regenerate` plus any icon scoring <= 6 (e.g. tiny-in-frame, flat) so common defects get retried too.
    let flagged = |a: &Value| -> Vec<String> {
        let mut v: Vec<String> = a["regenerate"].as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect();
        for p in a["per_icon"].as_array().into_iter().flatten() {
            let name = p["name"].as_str().unwrap_or("").to_string();
            if p["score"].as_u64().unwrap_or(10) <= 6 && !v.contains(&name) {
                v.push(name);
            }
        }
        v
    };
    while rounds < max_rounds {
        let todo = flagged(&audit);
        if todo.is_empty() {
            break;
        }
        rounds += 1;
        for name in &todo {
            let mut defects: Vec<String> = audit["defects"]
                .as_array()
                .into_iter()
                .flatten()
                .filter_map(Value::as_str)
                .filter_map(|d| d.strip_prefix(&format!("{name}: ")).map(String::from))
                .collect();
            for p in audit["samey_pairs"].as_array().into_iter().flatten() {
                let (a, b) = (p[0].as_str().unwrap_or(""), p[1].as_str().unwrap_or(""));
                if a == name || b == name {
                    defects.push(format!("samey with {}", if a == name { b } else { a }));
                }
            }
            let hint = defect_hints_to_prompt(&defects);
            let extra = if hint.is_empty() { "Make this icon's silhouette unique and its shading richer.".to_string() } else { hint };
            if let (Ok(bytes), Some(slot)) = (gen(name, &extra), pngs.iter_mut().find(|p| &p.0 == name)) {
                slot.1 = bytes;
                if !regenerated.contains(name) {
                    regenerated.push(name.clone());
                }
            }
        }
        audit = audit_pngs(pngs);
    }
    let unpassed = flagged(&audit);
    json!({
        "rounds": rounds,
        "regenerated": regenerated,
        "unpassed": unpassed,
        "passed": unpassed.is_empty(),
        "final_audit_score": audit["score_10"],
    })
}

fn is_procedural_ui_source(src: &str) -> bool {
    let low = src.trim().to_ascii_lowercase();
    matches!(
        low.as_str(),
        "procedural_fallback" | "procedural" | "rust_fallback" | "dev_placeholder" | "procedural_svg"
    )
}

/// Inspect `art/ui/**/slices.json` for procedural/placeholder fallback UI sprites.
pub fn detect_procedural_ui_slop(project_dir: &Path) -> Vec<String> {
    let mut hits: Vec<String> = Vec::new();
    let mut candidates = vec![project_dir.join("art/ui/slices.json")];
    if let Ok(rd) = std::fs::read_dir(project_dir.join("art/ui")) {
        for entry in rd.flatten() {
            let sub = entry.path().join("slices.json");
            if sub.is_file() && !candidates.contains(&sub) {
                candidates.push(sub);
            }
        }
    }
    for cand in candidates {
        let Ok(raw) = std::fs::read_to_string(&cand) else {
            continue;
        };
        let Ok(doc) = serde_json::from_str::<Value>(&raw) else {
            continue;
        };
        let rel = cand
            .strip_prefix(project_dir)
            .unwrap_or(&cand)
            .to_string_lossy()
            .replace('\\', "/");
        if let Some(obj) = doc.as_object() {
            for field in ["sheet_source", "source", "provider"] {
                if let Some(src) = obj.get(field).and_then(Value::as_str) {
                    if is_procedural_ui_source(src) {
                        hits.push(format!("{rel} ({field}={src})"));
                    }
                }
            }
            for (k, v) in obj {
                if let Some(item_obj) = v.as_object() {
                    for field in ["sheet_source", "source", "provider"] {
                        if let Some(src) = item_obj.get(field).and_then(Value::as_str) {
                            if is_procedural_ui_source(src) {
                                hits.push(format!("{rel}:{k} ({field}={src})"));
                            }
                        }
                    }
                }
            }
        }
    }
    hits.sort();
    hits.dedup();
    hits
}

/// Scaffold `src/shared/AnimeUiKit.luau`, `src/shared/R15AvatarKit.luau`, and
/// `src/shared/MaterialVariantsKit.luau` into a project, and optionally initialize
/// `wally.toml` with the `ui` profile (`Fusion = "elttob/fusion@0.3.0"`).
pub fn scaffold_anime_ui_kit(dir: &Path, with_wally_fusion: bool) -> Result<Value, String> {
    let shared_dir = dir.join("src/shared");
    std::fs::create_dir_all(&shared_dir).map_err(|e| format!("create src/shared: {e}"))?;

    let templates: [(&str, &str); 3] = [
        ("src/shared/AnimeUiKit.luau", include_str!("templates/AnimeUiKit.luau")),
        ("src/shared/R15AvatarKit.luau", include_str!("templates/R15AvatarKit.luau")),
        (
            "src/shared/MaterialVariantsKit.luau",
            include_str!("templates/MaterialVariantsKit.luau"),
        ),
    ];

    let mut files: Vec<String> = Vec::with_capacity(3);
    for (rel, contents) in templates {
        let abs = dir.join(rel);
        let tmp = abs.with_extension("luau.tmp-openro");
        std::fs::write(&tmp, contents.as_bytes())
            .and_then(|_| std::fs::rename(&tmp, &abs))
            .map_err(|e| format!("write {rel}: {e}"))?;
        files.push(rel.to_string());
    }

    let wally = if with_wally_fusion {
        Some(crate::projects::init_wally_manifest(dir, "ui")?)
    } else {
        None
    };

    Ok(json!({
        "ok": true,
        "path": "src/shared/AnimeUiKit.luau",
        "files": files,
        "wally": wally,
    }))
}

#[cfg(test)]
mod tests {
    #[test]
    fn defect_hints_map_to_targeted_fixes() {
        let d = |s: &str| s.to_string();
        let h = defect_hints_to_prompt(&[
            d("subject is tiny inside the canvas; scale up"),
            d("flat, low-contrast values (range 0.1); add"),
            d("samey with gem"),
            d("flat, low-contrast again"),
            d("is only 64x64; generate larger"),
        ]);
        assert!(h.contains("fill 80% of the frame") && h.contains("3-tone shading, specular glint, dark outline"));
        assert!(h.contains("different silhouette from the 'gem' icon, not a rounded square plate"));
        assert_eq!(h.matches("3-tone").count(), 1);
        assert_eq!(defect_hints_to_prompt(&[d("nothing known")]), "");
    }

    fn solid_png(c: [u8; 4], inset: usize) -> Vec<u8> {
        let n = 128usize;
        let mut px = vec![0u8; n * n * 4];
        for y in inset..n - inset {
            for x in inset..n - inset {
                let l = 1.1 - 0.9 * y as f32 / n as f32 + 0.2 * ((x as f32 * 0.4).sin() * (y as f32 * 0.3).cos());
                let p = [0, 1, 2].map(|k| (c[k] as f32 * l).clamp(0.0, 255.0) as u8);
                px[(y * n + x) * 4..][..4].copy_from_slice(&[p[0], p[1], p[2], c[3]]);
            }
        }
        encode_rgba_png(n as u32, n as u32, &px).unwrap()
    }

    #[test]
    fn polish_regenerates_then_reports_unpassed_within_cap() {
        let tiny = solid_png([200, 40, 40, 255], 56);
        let mut pngs = vec![("coin".to_string(), tiny.clone())];
        let mut calls: Vec<String> = Vec::new();
        let mut gen = |n: &str, extra: &str| -> Result<Vec<u8>, String> {
            calls.push(format!("{n}|{extra}"));
            Ok(tiny.clone())
        };
        let out = polish_icon_set(&mut pngs, 2, &mut gen);
        assert_eq!(out["rounds"], 2);
        assert_eq!(calls.len(), 2);
        assert!(calls[0].contains("fill 80% of the frame"), "{}", calls[0]);
        assert_eq!(out["unpassed"], json!(["coin"]));
        assert_eq!(out["passed"], false);
        assert_eq!(out["regenerated"], json!(["coin"]));
    }

    #[test]
    fn polish_is_noop_when_icons_pass_and_fixes_on_retry() {
        let tiny = solid_png([200, 40, 40, 255], 56);
        let good = solid_png([200, 40, 40, 255], 8);
        let mut pngs = vec![("coin".to_string(), tiny)];
        let mut gen = |_: &str, _: &str| Ok(good.clone());
        let out = polish_icon_set(&mut pngs, 2, &mut gen);
        assert_eq!(out["rounds"], 1);
        assert_eq!(out["passed"], true);
        let mut gen2 = |_: &str, _: &str| -> Result<Vec<u8>, String> { panic!("no regen expected") };
        assert_eq!(polish_icon_set(&mut pngs, 2, &mut gen2)["rounds"], 0);
    }

    #[test]
    fn flat_background_is_keyed_out_from_the_edges_only() {
        let n = 64usize;
        let mut px = vec![[0u8, 255, 0, 255]; n * n];
        for y in 16..48 { for x in 16..48 { px[y * n + x] = [200, 40, 40, 255]; } }
        for y in 28..36 { for x in 28..36 { px[y * n + x] = [60, 170, 60, 255]; } } // interior leaf green (not the key) must stay
        let png = encode_rgba_png(n as u32, n as u32, &px.concat()).unwrap();
        let out = cutout_flat_background(&png).expect("keyed");
        let (_, _, _, d) = crate::image_ops::decode_png_rgba_pure(&out).unwrap();
        assert_eq!(d[0][3], 0);
        assert_eq!(d[32 * n + 32][3], 255);
        assert_eq!(d[20 * n + 20][3], 255);
        assert!(cutout_flat_background(&out).is_none());
    }

    #[test]
    fn first_passing_icon_becomes_the_set_anchor_for_later_generations() {
        let d = std::env::temp_dir().join(format!("anchor-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(d.join("art/ui/obsidian")).unwrap();
        let good = solid_png([200, 40, 40, 255], 8);
        let pngs: Vec<(String, Vec<u8>)> = ["coin", "gem"].iter().map(|n| (n.to_string(), good.clone())).collect();
        for (n, b) in &pngs {
            std::fs::write(d.join(format!("art/ui/obsidian/{n}.png")), b).unwrap();
        }
        refresh_set_anchors(&d, "obsidian", &pngs);
        let refs = crate::style_lock::refs(&d);
        assert_eq!(refs.first().map(String::as_str), Some("art/ui/obsidian/coin.png"));
        assert!(refs.len() <= 3);
    }

    #[test]
    fn every_ui_prompt_carries_the_safe_art_rule() {
        assert!(build_single_icon_prompt("obsidian", "rock", None).unwrap().contains(SAFE_ART_RULE));
        assert!(build_ui_sheet_prompt("obsidian", "icons_sheet").unwrap().contains(SAFE_ART_RULE));
        assert!(build_ui_variant_prompt("obsidian", "icons_sheet", None, 1).unwrap().contains(SAFE_ART_RULE));
    }

    #[test]
    fn enclosed_key_colour_holes_are_removed_too() {
        let n = 64usize;
        let mut px = vec![[0u8, 255, 0, 255]; n * n];
        for y in 8..56 { for x in 8..56 { px[y * n + x] = [200, 40, 40, 255]; } }
        for y in 28..36 { for x in 28..36 { px[y * n + x] = [0, 255, 0, 255]; } } // enclosed hole
        let png = encode_rgba_png(n as u32, n as u32, &px.concat()).unwrap();
        let (_, _, _, d) = crate::image_ops::decode_png_rgba_pure(&cutout_flat_background(&png).unwrap()).unwrap();
        assert_eq!(d[32 * n + 32][3], 0);
        assert_eq!(d[12 * n + 12][3], 255);
    }

    #[test]
    fn refs_own_the_look_in_the_prompt() {
        let with = build_single_icon_prompt_for("obsidian", "coin", None, true).unwrap();
        assert!(with.contains("exactly the art style of the attached reference") && !with.contains("PBR glass"));
        assert!(build_single_icon_prompt("obsidian", "coin", None).unwrap().contains("PBR glass"));
    }

    #[test]
    fn single_icon_prompt_is_detailed_and_keyable() {
        let p = build_single_icon_prompt("obsidian", "rock", None).unwrap();
        assert!(p.contains("faceted grey-blue boulder") && p.contains("flat uniform pure"));
        assert!(build_single_icon_prompt("obsidian", "icon_gem", None).unwrap().contains("gem"));
    }

    #[test]
    fn single_icon_prompt_demands_unique_silhouette() {
        let p = build_single_icon_prompt("obsidian", "icon_gem", None).unwrap();
        assert!(p.contains("unique silhouette") && p.contains("no shared plate"));
    }

    use super::*;

    #[test]
    fn obsidian_and_studio_skins_prompt_renderer_and_sheet_source() {
        let obsidian = find_skin("obsidian").expect("obsidian skin");
        assert_eq!(obsidian.name, "Obsidian Glass");
        assert_eq!(obsidian.dark.surface, "#0D1022");
        assert_eq!(obsidian.dark.surface_elevated, "#141933");
        for skin_id in ["obsidian", "daylight", "crimson", "steel", "minimal"] {
            let sk = find_skin(skin_id).unwrap_or_else(|e| panic!("missing skin {skin_id}: {e}"));
            assert!(!sk.dark.accent.eq_ignore_ascii_case("#7CFF00"));
            assert!(!sk.dark.crest_trim.eq_ignore_ascii_case("#7CFF00"));
            for (mode, tok) in [("dark", &sk.dark), ("light", &sk.light)] {
                assert!(wcag_contrast_ratio(tok.text, tok.surface) >= 5.25, "{skin_id} {mode} text");
                assert!(wcag_contrast_ratio(tok.text_muted, tok.surface) >= 5.25, "{skin_id} {mode} muted");
                assert!(wcag_contrast_ratio(tok.accent_fg, tok.accent) >= 5.25, "{skin_id} {mode} accent");
                assert!(wcag_contrast_ratio(tok.danger_fg, tok.danger) >= 5.25, "{skin_id} {mode} danger");
            }
        }

        let prompt = build_ui_variant_prompt("obsidian", "panels_sheet", Some("Obsidian Cel"), 1).unwrap();
        assert!(!prompt.contains('\n'));
        assert!(prompt.contains("Obsidian Glass"));
        assert!(prompt.contains("ZERO lime-green wireframe borders"));

        let dir = crate::config::scratch_root().join(format!("openro-ui-kit-w6-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        let proj = dir.join("proj");
        std::fs::create_dir_all(&proj).unwrap();
        let store = SecretStore::for_data_dir(&dir);

        let res = generate_ui_kit(
            &proj,
            &store,
            None,
            &json!({
                "skin": "obsidian",
                "sheet": "panels_sheet",
                "procedural_fallback": true,
                "allow_dev_placeholder": true,
            }),
        )
        .expect("procedural panels_sheet");
        assert_eq!(res["ok"], true);
        assert_eq!(res["skin"], "obsidian");
        assert_eq!(res["sheet_source"], "procedural_fallback");
        let slices: Value = serde_json::from_str(
            &std::fs::read_to_string(proj.join("art/ui/slices.json")).unwrap(),
        )
        .unwrap();
        assert_eq!(slices["sheet_source"], "procedural_fallback");
        assert_eq!(
            slices["obsidian/modal_glass"]["sheet_source"],
            "procedural_fallback"
        );

        let icons = generate_ui_kit(
            &proj,
            &store,
            None,
            &json!({
                "skin": "obsidian",
                "sheet": "cartoon_icons_sheet",
                "procedural_fallback": true,
                "allow_dev_placeholder": true,
            }),
        )
        .expect("procedural cartoon_icons_sheet");
        assert_eq!(icons["ok"], true);
        assert!(proj.join("art/ui/obsidian/icon_clover.png").is_file());

        // Verify chatgpt-sourced sheet metadata propagation via existing sheet_path + sheet_source.
        let chatgpt_res = generate_ui_kit(
            &proj,
            &store,
            None,
            &json!({
                "skin": "obsidian",
                "sheet": "panels_sheet",
                "sheet_path": "art/ui/sheets/obsidian_panels_sheet.png",
                "sheet_source": "chatgpt",
            }),
        )
        .expect("chatgpt sheet_path slice");
        assert_eq!(chatgpt_res["sheet_source"], "chatgpt");
        let slices2: Value = serde_json::from_str(
            &std::fs::read_to_string(proj.join("art/ui/slices.json")).unwrap(),
        )
        .unwrap();
        assert_eq!(slices2["sheet_source"], "chatgpt");
        assert_eq!(slices2["obsidian/modal_glass"]["sheet_source"], "chatgpt");

        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn click_modality_focus_guard_wired_in_frontend_entry_and_css() {
        let main_tsx = include_str!("../frontend/src/main.tsx");
        let index_css = include_str!("../frontend/src/index.css");
        let composer_tsx = include_str!("../frontend/src/app/ChatComposer.tsx");
        assert!(main_tsx.contains("inputModality = \"pointer\""));
        assert!(main_tsx.contains("inputModality = \"keyboard\""));
        assert!(index_css.contains("html[data-input-modality=\"pointer\"]"));
        assert!(index_css.contains("html[data-input-modality=\"keyboard\"] :focus-visible"));
        assert!(!composer_tsx.contains("focus-within:border-focus"));
        assert!(!composer_tsx.contains("focus-within:ring-focus"));
    }

    #[test]
    fn obsidian_svg_sheets_slice_cleanly_with_zero_magenta_leak() {
        let dir = crate::config::scratch_root().join(format!("openro-ui-kit-w7-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        let proj = dir.join("proj");
        std::fs::create_dir_all(&proj).unwrap();
        let store = SecretStore::for_data_dir(&dir);

        let icons = generate_ui_kit(
            &proj,
            &store,
            None,
            &json!({
                "skin": "obsidian",
                "sheet": "cartoon_icons_sheet",
                "procedural_fallback": true,
                "allow_dev_placeholder": true,
            }),
        )
        .expect("procedural cartoon_icons_sheet");
        assert_eq!(icons["ok"], true);
        assert_eq!(icons["sliced_count"], 12);

        let panels = generate_ui_kit(
            &proj,
            &store,
            None,
            &json!({
                "skin": "obsidian",
                "sheet": "panels_sheet",
                "procedural_fallback": true,
                "allow_dev_placeholder": true,
            }),
        )
        .expect("procedural panels_sheet");
        assert_eq!(panels["ok"], true);
        assert_eq!(panels["sliced_count"], 8);

        let faces = generate_ui_kit(
            &proj,
            &store,
            None,
            &json!({
                "skin": "obsidian",
                "sheet": "anime_faces_sheet",
                "procedural_fallback": true,
                "allow_dev_placeholder": true,
            }),
        )
        .expect("procedural anime_faces_sheet");
        assert_eq!(faces["ok"], true);
        assert_eq!(faces["sliced_count"], 8);

        let chrome = generate_ui_kit(
            &proj,
            &store,
            None,
            &json!({
                "skin": "obsidian",
                "sheet": "chrome_sheet",
                "procedural_fallback": true,
                "allow_dev_placeholder": true,
            }),
        )
        .expect("procedural chrome_sheet");
        assert_eq!(chrome["ok"], true);
        assert_eq!(chrome["sliced_count"], 8);

        for rel in [
            "art/ui/obsidian/icon_swords.png",
            "art/ui/obsidian/modal_glass.png",
            "art/ui/obsidian/title_ribbon.png",
            "art/ui/obsidian/close_orb.png",
            "art/ui/obsidian/face_hero_determined.png",
            "art/ui/obsidian/face_rival_fierce.png",
            "art/ui/obsidian/face_merchant_cheerful.png",
            "art/ui/obsidian/face_shadow_glow.png",
        ] {
            let png_bytes = std::fs::read(proj.join(rel)).unwrap();
            let (w, h, has_alpha, rgba) =
                crate::image_ops::decode_png_rgba_pure(&png_bytes).expect(rel);
            assert!(w > 0 && h > 0, "{rel}: empty dimensions");
            assert!(has_alpha, "{rel}: missing alpha channel");
            let magenta_leaks = rgba
                .iter()
                .filter(|px| px[0] >= 220 && px[2] >= 220 && px[1] <= 35 && px[3] > 16)
                .count();
            assert_eq!(magenta_leaks, 0, "{rel}: unexpected #FF00FF chroma leak pixels");
        }

        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn true_dark_acx_tokens_and_layout_twists_meet_wcag_and_preset_contract() {
        let tokens = true_dark_obsidian_default_tokens();
        let surfaces = tokens["surfaces"].as_object().unwrap();
        for key in ["bg_base", "surface", "surface_alt", "surface_elevated", "window_matte", "hud_tile"] {
            let bg = surfaces[key].as_str().unwrap();
            assert!(
                wcag_contrast_ratio("#FFFFFF", bg) >= 5.25,
                "{key} ({bg}) white contrast < 5.25"
            );
            assert!(
                wcag_contrast_ratio("#8892A6", bg) >= 5.25,
                "{key} ({bg}) muted contrast < 5.25"
            );
        }
        let ctas = tokens["ctas"].as_object().unwrap();
        for (name, pair) in ctas {
            let bg = pair["bg"].as_str().unwrap();
            let fg = pair["fg"].as_str().unwrap();
            let ratio = wcag_contrast_ratio(fg, bg);
            assert!(ratio >= 5.25, "CTA {name} ({fg} on {bg}) contrast {ratio:.2} < 5.25");
        }
        assert_eq!(tokens["geometry"]["corner_radius_px"], json!(10));
        assert_eq!(tokens["geometry"]["depth_px"], json!(0));
        assert_eq!(tokens["geometry"]["stroke_px"], json!(1.5));
        assert_eq!(tokens["readability"]["min_body_px"], json!(14));
        assert_eq!(tokens["readability"]["card_icon_px"], json!(56));
        assert_eq!(tokens["impact_animation"]["ban_generic_speedlines"], json!(true));
        assert_eq!(tokens["progressive_disclosure"]["default_enabled"], json!(true));
        assert_eq!(tokens["progressive_disclosure"]["one_primary_job_per_screen"], json!(true));
        assert_eq!(tokens["progressive_disclosure"]["max_resting_primary_actions"], json!(2));
        assert_eq!(tokens["progressive_disclosure"]["zero_hud_rail_collisions"], json!(true));
        assert_eq!(tokens["progressive_disclosure"]["zero_duplicated_mobile_info"], json!(true));
        assert!(prompt_guidance().contains("Progressive Disclosure"));

        let twists = layout_twists();
        assert_eq!(twists.len(), 5);
        for expected in crate::taste_packs::LAYOUT_TWIST_IDS {
            let t = find_layout_twist(expected).unwrap_or_else(|e| panic!("missing {expected}: {e}"));
            assert!(t.mobile_safe);
            assert!(
                t.settings_placement == "top_right_corner" || t.settings_placement == "side_hud_rail",
                "invalid settings_placement {}",
                t.settings_placement
            );
        }
        let presets = presets_json();
        assert_eq!(presets["layout_twists"].as_array().unwrap().len(), 5);
    }

    #[test]
    fn shipped_acx_luau_templates_pass_static_analysis_and_expose_required_apis() {
        let anime_ui = include_str!("templates/AnimeUiKit.luau");
        let skill_tree = include_str!("templates/SkillTreeKit.luau");
        let cutin = include_str!("templates/CinematicCutInKit.luau");

        for (name, src) in [
            ("ReplicatedStorage.Shared.AnimeUiKit", anime_ui),
            ("ReplicatedStorage.Shared.SkillTreeKit", skill_tree),
            ("ReplicatedStorage.Shared.CinematicCutInKit", cutin),
        ] {
            assert!(src.starts_with("--!strict"), "{name} must be --!strict");
            let rep = crate::luau_check::analyze_script(name, src);
            assert_eq!(rep.error_count(), 0, "{name} errors: {:?}", rep.errors());
            assert_eq!(rep.warning_count(), 0, "{name} warnings: {:?}", rep.warnings());
            assert!(!src.contains("fx_speedlines"), "{name} must not use generic fx_speedlines");
            assert!(!src.contains("CinematicSpeedlines"), "{name} must not use CinematicSpeedlines");
        }

        // AnimeUiKit True Dark ACX APIs & removal of AttachCornerFiligree
        assert!(!anime_ui.contains("AttachCornerFiligree"), "AttachCornerFiligree must be removed");
        for api in [
            "CreateHudTile",
            "CreateActionButton",
            "CreateAcxWindow",
            "CreateScrollableCardList",
            "ResolveThemedIcon",
            "CreateSummonGateSequence",
            "PlaySakugaImpactFrames",
            "glassTransparency = 0.10",
        ] {
            assert!(anime_ui.contains(api), "AnimeUiKit missing {api}");
        }

        // SkillTreeKit multi-topology constellation engine (>= 10 topologies + beams + icons + headshots)
        for marker in [
            "ConstellationTemplates",
            "DagTopologies",
            "computeCharacterCoords",
            "buildCharacterGraph",
            "buildEdgeConnector",
            "buildHeadshotAvatar",
            "renderConstellation",
            "hex_void",
            "shrine_fan",
            "monarch_spire",
            "sun_spiral",
            "ultra_pillar",
            "cross_blade",
            "lightning_zig",
            "eclipse_scythe",
            "seraph_wings",
            "bastion_crest",
            "crescent_moon",
            "domain_star",
        ] {
            assert!(skill_tree.contains(marker), "SkillTreeKit missing {marker}");
        }

        // CinematicCutInKit TitleContent wrapper + face clearance + Sakuga impact frames + markers
        for marker in [
            "24 FPS",
            "12-frame",
            "transient CanvasGroup",
            "CinematicTitleBanner",
            "TitleContent",
            "buildTitleBanner",
            "SakugaImpactFrame",
        ] {
            assert!(cutin.contains(marker), "CinematicCutInKit missing {marker}");
        }
    }
}

#[cfg(test)]
mod ref_prompt_gate {
    /// The ChatGPT driver treats these words as character art and refuses the prompt
    /// unless it names a camera angle, which failed every reference-guided icon.
    #[test]
    fn reference_instruction_does_not_read_as_character_art() {
        for text in [super::REF_STYLE_INSTRUCTION, super::SAFE_ART_RULE] {
            let low = text.to_lowercase();
            assert!(!low.contains("character") && !low.contains("people"), "{text}");
        }
    }
}

#[cfg(test)]
mod bare_icon_names {
    /// "coin" once borrowed the sheet's "octagonal emblem" wording and came out as a framed badge.
    #[test]
    fn bare_name_gets_the_object_description() {
        let p = super::build_single_icon_prompt("obsidian", "coin", None).unwrap();
        assert!(p.contains("thick gold coin") && !p.contains("octagonal"));
    }

    #[test]
    fn style_locked_icon_sheet_prompt_enforces_acx_black_gutters_and_zero_text() {
        let p22 = super::build_style_locked_icon_sheet_prompt(
            "2x2",
            &[
                ("gp_vip", "bold golden sovereign VIP crown with crimson ruby gem"),
                ("gp_double_luck", "vibrant emerald four-leaf shamrock clover with sparkles"),
                ("gp_ultra_luck", "cosmic sky-blue prism star amulet in swirling ring"),
                ("gp_fast_multi_roll", "fiery orange turbo summon sphere with twin lightning bolts"),
            ],
        )
        .unwrap();
        assert!(p22.contains("#000000") && p22.contains("attached reference image 1"));
        assert!(p22.contains("zero text") && !p22.to_lowercase().contains("character"));

        let p21 = super::build_style_locked_icon_sheet_prompt(
            "2x1",
            &[
                ("gp_double_currency", "golden coin stack overlapping an emerald crystal shard"),
                ("gp_extra_squad_slot", "fanned quartet of cobalt deck cards above a tactical crest"),
            ],
        )
        .unwrap();
        assert!(p21.contains("Landscape 16:9 2x1") && p21.contains("Left half:") && p21.contains("Right half:"));
        assert!(super::build_style_locked_icon_sheet_prompt("2x2", &[("a", "b")]).is_err());
    }

    #[test]
    fn cutout_flat_background_bleeds_rgb_into_transparent_edge_and_protects_black_ink() {
        // 1. Chroma key edge pixel gets RGB bled from adjacent coral pixel while keeping alpha = 0
        let n = 16usize;
        let mut green_px = vec![[0u8, 255, 0, 255]; n * n];
        for y in 4..12 {
            for x in 4..12 {
                green_px[y * n + x] = [220, 60, 40, 255];
            }
        }
        let png = super::encode_rgba_png(n as u32, n as u32, &green_px.concat()).unwrap();
        let out = super::cutout_flat_background(&png).unwrap();
        let (_, _, _, d) = crate::image_ops::decode_png_rgba_pure(&out).unwrap();
        let border_px = d[3 * n + 4];
        assert_eq!(border_px[3], 0);
        assert!(border_px[0] > 180 && border_px[1] < 100, "expected alpha-bleed RGB, got {border_px:?}");

        // 2. Pure #000000 sheet preserves thin 2px black internal ink line inside a golden icon
        let m = 32usize;
        let mut blk_px = vec![[0u8, 0, 0, 255]; m * m];
        for y in 6..26 {
            for x in 6..26 {
                blk_px[y * m + x] = [250, 204, 21, 255];
            }
        }
        // Thin 2x12 internal ink stripe (< 8x8 & < 120px)
        for y in 10..22 {
            for x in 15..17 {
                blk_px[y * m + x] = [0, 0, 0, 255];
            }
        }
        let bpng = super::encode_rgba_png(m as u32, m as u32, &blk_px.concat()).unwrap();
        let bout = super::cutout_flat_background(&bpng).unwrap();
        let (_, _, _, bd) = crate::image_ops::decode_png_rgba_pure(&bout).unwrap();
        assert_eq!(bd[0][3], 0, "outer pure black must key transparent");
        assert_eq!(bd[16 * m + 15][3], 255, "internal thin black ink crease must remain opaque");
    }

    #[test]
    fn compose_acx_store_badge_renders_512_obsidian_with_centered_icon_and_glow() {
        let mut icon = vec![[0u8, 0, 0, 0]; 64 * 64];
        for y in 12..52 {
            for x in 12..52 {
                icon[y * 64 + x] = [250, 204, 21, 255];
            }
        }
        let icon_png = super::encode_rgba_png(64, 64, &icon.concat()).unwrap();
        let badge_png = super::compose_acx_store_badge(&icon_png, "#FACC15").unwrap();
        let (w, h, _, bd) = crate::image_ops::decode_png_rgba_pure(&badge_png).unwrap();
        assert_eq!((w, h), (512, 512));
        assert!(bd[0][0] <= 12 && bd[0][1] <= 12 && bd[0][2] <= 18, "dark obsidian corner {:?}", bd[0]);
        let ctr = bd[256 * 512 + 256];
        assert!(ctr[0] > 230 && ctr[1] > 180 && ctr[2] < 50, "centered gold hero icon {:?}", ctr);
    }
}
