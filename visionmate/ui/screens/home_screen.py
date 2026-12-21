"""Screen 4: Accessible High-Contrast Home Dashboard."""

from __future__ import annotations

from pathlib import Path

from kivy.animation import Animation
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.screenmanager import NoTransition, Screen, ScreenManager
from kivy.uix.scrollview import ScrollView
from kivymd.uix.button import MDIconButton
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDIcon, MDLabel
from kivymd.uix.selectioncontrol import MDSwitch

from visionmate.core.haptics import HapticPattern
from visionmate.core.platform_utils import (
    get_app_data_dir,
    get_asset_path,
    pick_profile_photo_async,
)
from visionmate.ui import theme
from visionmate.ui.widgets import (
    AccessibleCard,
    AnimatedARScanOverlay,
    AnimatedNeonWaveOverlay,
    AnimatedVioletBackdrop,
    CircularAvatar,
    VisionMateBaseScreen,
)
from visionmate.voice import SpeechPriority


class HomeDashboardScreen(VisionMateBaseScreen):
    screen_title = "VisionMate Home"
    spoken_intro = ""

    def __init__(self, coordinator, app_ref, **kwargs) -> None:
        super().__init__(coordinator, app_ref, **kwargs)
        self._welcome_lbl: MDLabel | None = None
        self._view_sm: ScreenManager | None = None
        self._profile_name_lbl: MDLabel | None = None
        self._profile_row_name_lbl: MDLabel | None = None
        self._profile_lang_lbl: MDLabel | None = None
        self._voice_switch: MDSwitch | None = None
        self._haptic_switch: MDSwitch | None = None
        self._landing_hero_img: Image | None = None
        self._landing_ar: AnimatedARScanOverlay | None = None
        self._landing_pills: list[tuple[MDCard, float]] = []
        self._continue_btn: MDCard | None = None
        self._profile_wave: AnimatedNeonWaveOverlay | None = None
        self._profile_avatar: CircularAvatar | None = None
        self._profile_sub_lbl: MDLabel | None = None
        self._picking_photo: bool = False
        self._show_landing_next: bool = True
        self._show_profile_next: bool = False
        self._dash_backdrop: AnimatedVioletBackdrop | None = None
        self._dash_wave: AnimatedNeonWaveOverlay | None = None
        self._dash_avatar: CircularAvatar | None = None
        self._sos_banner_card: MDCard | None = None

    def build_ui(self) -> None:
        self._view_sm = ScreenManager(transition=NoTransition())
        landing_scr = Screen(name="landing")
        landing_scr.add_widget(self._build_landing_view())
        dashboard_scr = Screen(name="dashboard")
        dashboard_scr.add_widget(self._build_dashboard_view())
        profile_scr = Screen(name="profile")
        profile_scr.add_widget(self._build_profile_view())
        self._view_sm.add_widget(landing_scr)
        self._view_sm.add_widget(dashboard_scr)
        self._view_sm.add_widget(profile_scr)
        self._view_sm.current = "landing"
        self.add_widget(self._view_sm)

    @staticmethod
    def _make_ar_callout(icon_name: str, label: str, distance: str, pos_hint: dict) -> MDCard:
        pill = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.11, 0.06, 0.24, 0.86),
            line_color=(0.66, 0.35, 0.98, 0.95),
            line_width=1.2,
            radius=[dp(14)],
            orientation="horizontal",
            padding=(dp(10), dp(6)),
            spacing=dp(8),
            size_hint=(None, None),
            size=(dp(148), dp(48)),
            pos_hint=pos_hint,
        )
        pill.add_widget(
            MDIcon(
                icon=icon_name,
                theme_icon_color="Custom",
                icon_color=(0.95, 0.96, 1.0, 1.0),
                font_size=dp(22),
                pos_hint={"center_y": 0.5},
            )
        )
        text_col = BoxLayout(orientation="vertical", spacing=dp(1), pos_hint={"center_y": 0.5})
        text_col.add_widget(
            MDLabel(
                text=label,
                theme_text_color="Custom",
                text_color=(1.0, 1.0, 1.0, 1.0),
                bold=True,
                font_style="Label",
                role="large",
                size_hint_y=None,
                height=dp(18),
            )
        )
        text_col.add_widget(
            MDLabel(
                text=distance,
                theme_text_color="Custom",
                text_color=(0.82, 0.78, 0.96, 1.0),
                font_style="Body",
                role="small",
                size_hint_y=None,
                height=dp(14),
            )
        )
        pill.add_widget(text_col)
        return pill

    def _build_landing_view(self) -> FloatLayout:
        canvas_root = FloatLayout()

        hero_path = get_asset_path("icons", "home_hero.jpg")
        if hero_path.exists():
            self._landing_hero_img = Image(
                source=str(hero_path),
                fit_mode="cover",
                size_hint=(1.04, 1.04),
                pos_hint={"x": 0.0, "y": 0.0},
            )
            canvas_root.add_widget(self._landing_hero_img)

        # Top & bottom midnight-violet scrim bands so typography stays sharp & high contrast
        canvas_root.add_widget(
            MDCard(
                style="filled",
                theme_bg_color="Custom",
                md_bg_color=(0.04, 0.02, 0.12, 0.68),
                radius=[0],
                size_hint=(1, 0.25),
                pos_hint={"x": 0, "top": 1.0},
            )
        )
        canvas_root.add_widget(
            MDCard(
                style="filled",
                theme_bg_color="Custom",
                md_bg_color=(0.03, 0.02, 0.10, 0.74),
                radius=[0],
                size_hint=(1, 0.26),
                pos_hint={"x": 0, "y": 0.0},
            )
        )

        # Animated AR scan reticle, sweeping laser, and leader connectors over hero scene
        self._landing_ar = AnimatedARScanOverlay(
            reticle_center=(0.43, 0.56),
            reticle_size=(0.24, 0.20),
            nodes=((0.44, 0.65), (0.52, 0.53), (0.48, 0.41)),
            targets=((0.58, 0.65), (0.58, 0.52), (0.58, 0.39)),
            size_hint=(1, 1),
            pos_hint={"x": 0, "y": 0},
        )
        canvas_root.add_widget(self._landing_ar)

        # Top brand header overlay
        brand_box = BoxLayout(
            orientation="vertical",
            spacing=dp(4),
            size_hint=(1, None),
            height=dp(146),
            padding=(dp(20), dp(14), dp(20), 0),
            pos_hint={"top": 1.0, "center_x": 0.5},
        )
        eye_badge = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.10, 0.05, 0.24, 0.94),
            line_color=(0.70, 0.42, 1.0, 1.0),
            line_width=1.5,
            radius=[dp(22)],
            size_hint=(None, None),
            size=(dp(44), dp(44)),
            pos_hint={"center_x": 0.5},
        )
        ew = FloatLayout(size_hint=(1, 1))
        ew.add_widget(
            MDIcon(
                icon="eye-outline",
                theme_icon_color="Custom",
                icon_color=(0.98, 0.80, 0.30, 1.0),
                font_size=dp(24),
                pos_hint={"center_x": 0.5, "center_y": 0.5},
            )
        )
        eye_badge.add_widget(ew)
        brand_box.add_widget(eye_badge)
        brand_box.add_widget(
            MDLabel(
                text="[color=#FFFFFF]Vision[/color][color=#A855F7]Mate[/color]",
                markup=True,
                halign="center",
                bold=True,
                font_style="Headline",
                role="large",
                size_hint_y=None,
                height=dp(38),
            )
        )
        brand_box.add_widget(
            MDLabel(
                text="An Assistive Vision App for\nthe Visually Impaired",
                halign="center",
                theme_text_color="Custom",
                text_color=(0.92, 0.91, 0.98, 1.0),
                font_style="Body",
                role="medium",
                size_hint_y=None,
                height=dp(42),
            )
        )
        canvas_root.add_widget(brand_box)

        # Floating AR detection callouts matching reference Image 3 (with gentle float animation)
        self._landing_pills.clear()
        for ic, lbl, dist, top_y in (
            ("bus", "Bus Stop", "12 m", 0.68),
            ("seat", "Bench", "5 m", 0.55),
            ("stairs", "Stairs", "8 m", 0.42),
        ):
            pill = self._make_ar_callout(ic, lbl, dist, {"right": 0.94, "top": top_y})
            self._landing_pills.append((pill, top_y))
            canvas_root.add_widget(pill)

        # Glowing purple "Tap to Continue ->" pill button
        continue_btn = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.45, 0.16, 0.88, 0.96),
            line_color=(0.78, 0.58, 1.0, 1.0),
            line_width=1.8,
            radius=[dp(28)],
            orientation="horizontal",
            padding=(dp(20), dp(10)),
            spacing=dp(12),
            size_hint=(0.88, None),
            height=dp(58),
            pos_hint={"center_x": 0.5, "y": 0.13},
        )
        self._continue_btn = continue_btn
        continue_btn.bind(on_release=lambda *_: self._show_dashboard())
        continue_btn.add_widget(
            MDIcon(
                icon="gesture-tap",
                theme_icon_color="Custom",
                icon_color=(1.0, 1.0, 1.0, 1.0),
                font_size=dp(26),
                pos_hint={"center_y": 0.5},
            )
        )
        continue_btn.add_widget(
            MDLabel(
                text="Tap to Continue",
                halign="center",
                theme_text_color="Custom",
                text_color=(1.0, 1.0, 1.0, 1.0),
                bold=True,
                font_style="Title",
                role="medium",
                pos_hint={"center_y": 0.5},
            )
        )
        continue_btn.add_widget(
            MDIcon(
                icon="arrow-right",
                theme_icon_color="Custom",
                icon_color=(1.0, 1.0, 1.0, 1.0),
                font_size=dp(24),
                pos_hint={"center_y": 0.5},
            )
        )
        canvas_root.add_widget(continue_btn)

        # Bottom navigation bar (Home, Profile, Setting)
        nav_bar = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.05, 0.04, 0.13, 0.96),
            line_color=(0.24, 0.18, 0.42, 0.8),
            line_width=1,
            radius=[dp(20), dp(20), 0, 0],
            orientation="horizontal",
            padding=(dp(14), dp(8)),
            spacing=dp(10),
            size_hint=(1, None),
            height=dp(72),
            pos_hint={"x": 0, "y": 0},
        )

        def _nav_item(icon_name: str, text: str, active: bool, cb) -> MDCard:
            item = MDCard(
                style="filled",
                theme_bg_color="Custom",
                md_bg_color=(0.42, 0.15, 0.85, 1.0) if active else (0, 0, 0, 0),
                radius=[dp(14)],
                orientation="vertical",
                padding=(dp(6), dp(4)),
                spacing=dp(2),
                size_hint_x=1 / 3,
            )
            item.bind(on_release=lambda *_: cb())
            item.add_widget(
                MDIcon(
                    icon=icon_name,
                    theme_icon_color="Custom",
                    icon_color=(1.0, 1.0, 1.0, 1.0) if active else (0.80, 0.82, 0.92, 1.0),
                    font_size=dp(22),
                    pos_hint={"center_x": 0.5},
                )
            )
            item.add_widget(
                MDLabel(
                    text=text,
                    halign="center",
                    theme_text_color="Custom",
                    text_color=(1.0, 1.0, 1.0, 1.0) if active else (0.80, 0.82, 0.92, 1.0),
                    bold=active,
                    font_style="Label",
                    role="small",
                    size_hint_y=None,
                    height=dp(16),
                )
            )
            return item

        nav_bar.add_widget(_nav_item("home-outline", "Home", True, lambda: self._show_landing(announce=False)))
        nav_bar.add_widget(_nav_item("account-outline", "Profile", False, self._show_profile))
        nav_bar.add_widget(_nav_item("cog-outline", "Setting", False, lambda: self.go_to("settings")))
        canvas_root.add_widget(nav_bar)
        return canvas_root

    def _build_profile_view(self) -> BoxLayout:
        root = BoxLayout(orientation="vertical")

        scroll = ScrollView(do_scroll_x=False, size_hint_y=1)
        body = BoxLayout(
            orientation="vertical",
            padding=(dp(16), dp(12), dp(16), dp(16)),
            spacing=dp(12),
            size_hint_y=None,
        )
        body.bind(minimum_height=body.setter("height"))

        # Top brand row + notification bell
        top_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(44), spacing=dp(8))
        top_row.add_widget(
            MDIcon(
                icon="eye-outline",
                theme_icon_color="Custom",
                icon_color=(0.66, 0.35, 0.98, 1.0),
                font_size=dp(26),
                pos_hint={"center_y": 0.5},
            )
        )
        top_row.add_widget(
            MDLabel(
                text="[color=#FFFFFF]Vision[/color][color=#A855F7]Mate[/color]",
                markup=True,
                bold=True,
                font_style="Title",
                role="large",
                pos_hint={"center_y": 0.5},
            )
        )
        bell_btn = MDIconButton(
            icon="bell-outline",
            style="tonal",
            theme_bg_color="Custom",
            md_bg_color=(0.11, 0.08, 0.22, 1.0),
            theme_icon_color="Custom",
            icon_color=(0.94, 0.94, 0.98, 1.0),
            size_hint=(None, None),
            size=(dp(40), dp(40)),
        )
        top_row.add_widget(bell_btn)
        body.add_widget(top_row)

        # Page title & subtitle
        body.add_widget(
            MDLabel(
                text="My Profile",
                theme_text_color="Custom",
                text_color=theme.TEXT_PRIMARY,
                bold=True,
                font_style="Headline",
                role="small",
                size_hint_y=None,
                height=dp(30),
            )
        )
        body.add_widget(
            MDLabel(
                text="Manage your account and accessibility preferences",
                theme_text_color="Custom",
                text_color=theme.TEXT_SECONDARY,
                font_style="Body",
                role="small",
                size_hint_y=None,
                height=dp(18),
            )
        )

        # Purple-tinted Profile Hero Card with real circular avatar & animated neon wave
        hero = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.12, 0.06, 0.25, 0.96),
            line_color=(0.56, 0.30, 0.94, 0.9),
            line_width=1.4,
            radius=[dp(18)],
            size_hint_y=None,
            height=dp(144),
        )
        hero_float = FloatLayout(size_hint=(1, 1))
        self._profile_wave = AnimatedNeonWaveOverlay(
            wave_y_ratio=0.35,
            size_hint=(1, None),
            height=dp(28),
            pos_hint={"x": 0, "y": 0},
        )
        hero_float.add_widget(self._profile_wave)
        hero_float.add_widget(
            MDIcon(
                icon="walk",
                theme_icon_color="Custom",
                icon_color=(0.66, 0.35, 0.98, 0.34),
                font_size=dp(64),
                pos_hint={"right": 0.96, "center_y": 0.58},
            )
        )
        hero_row = BoxLayout(
            orientation="horizontal",
            padding=(dp(14), dp(10), dp(14), dp(34)),
            spacing=dp(14),
            size_hint=(1, 1),
            pos_hint={"x": 0, "y": 0},
        )
        avatar_btn = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0, 0, 0, 0),
            radius=[dp(39)],
            size_hint=(None, None),
            size=(dp(78), dp(78)),
            pos_hint={"center_y": 0.5},
        )
        avatar_btn.bind(on_release=lambda *_: self._pick_profile_photo())
        avatar_box = FloatLayout(size_hint=(1, 1))
        self._profile_avatar = CircularAvatar(
            image_path=self._resolve_profile_avatar_path(),
            size_dp=72,
            pos_hint={"center_x": 0.5, "center_y": 0.5},
        )
        avatar_box.add_widget(self._profile_avatar)
        cam_badge = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.94, 0.94, 0.98, 1.0),
            line_color=(0.48, 0.22, 0.96, 1.0),
            line_width=1.2,
            radius=[dp(12)],
            size_hint=(None, None),
            size=(dp(24), dp(24)),
            pos_hint={"right": 0.98, "y": 0.02},
        )
        cam_wrap = FloatLayout(size_hint=(1, 1))
        cam_wrap.add_widget(
            MDIcon(
                icon="camera",
                theme_icon_color="Custom",
                icon_color=theme.TEXT_DARK,
                font_size=dp(14),
                pos_hint={"center_x": 0.5, "center_y": 0.5},
            )
        )
        cam_badge.add_widget(cam_wrap)
        cam_badge.bind(on_release=lambda *_: self._pick_profile_photo())
        avatar_box.add_widget(cam_badge)
        avatar_btn.add_widget(avatar_box)
        hero_row.add_widget(avatar_btn)

        hero_info = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None, pos_hint={"center_y": 0.5})
        hero_info.bind(minimum_height=hero_info.setter("height"))
        self._profile_name_lbl = MDLabel(
            text="Guest",
            theme_text_color="Custom",
            text_color=theme.TEXT_PRIMARY,
            bold=True,
            font_style="Title",
            role="medium",
            size_hint_y=None,
            height=dp(26),
        )
        hero_info.add_widget(self._profile_name_lbl)
        self._profile_sub_lbl = MDLabel(
            text="VisionMate User • Tap photo",
            theme_text_color="Custom",
            text_color=theme.TEXT_SECONDARY,
            font_style="Body",
            role="small",
            size_hint_y=None,
            height=dp(20),
        )
        hero_info.add_widget(self._profile_sub_lbl)
        badge = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.07, 0.24, 0.16, 0.95),
            line_color=(0.13, 0.77, 0.37, 0.9),
            line_width=1,
            radius=[dp(12)],
            orientation="horizontal",
            padding=(dp(8), dp(2)),
            spacing=dp(6),
            size_hint=(None, None),
            size=(dp(128), dp(24)),
        )
        badge.add_widget(
            MDIcon(
                icon="check-circle",
                theme_icon_color="Custom",
                icon_color=theme.STATUS_SAFE,
                font_size=dp(14),
                pos_hint={"center_y": 0.5},
            )
        )
        badge.add_widget(
            MDLabel(
                text="Offline Profile",
                theme_text_color="Custom",
                text_color=(0.68, 0.96, 0.78, 1.0),
                bold=True,
                font_style="Label",
                role="small",
                pos_hint={"center_y": 0.5},
            )
        )
        hero_info.add_widget(badge)
        hero_row.add_widget(hero_info)
        hero_float.add_widget(hero_row)
        hero.add_widget(hero_float)
        body.add_widget(hero)

        # Account details card (Name & PIN/Password)
        acct_card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.08, 0.07, 0.18, 0.95),
            line_color=(0.24, 0.18, 0.42, 0.9),
            line_width=1,
            radius=[dp(16)],
            orientation="vertical",
            padding=(dp(14), dp(10)),
            spacing=dp(6),
            size_hint_y=None,
            height=dp(112),
        )
        acct_card.bind(minimum_height=acct_card.setter("height"))

        def _acct_row(icon_name: str, label: str, value_lbl: MDLabel, cb) -> BoxLayout:
            row = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(44))
            row.add_widget(
                MDIcon(
                    icon=icon_name,
                    theme_icon_color="Custom",
                    icon_color=theme.TEXT_SECONDARY,
                    font_size=dp(20),
                    size_hint=(None, None),
                    size=(dp(24), dp(24)),
                    pos_hint={"center_y": 0.5},
                )
            )
            row.add_widget(
                MDLabel(
                    text=label,
                    theme_text_color="Custom",
                    text_color=theme.TEXT_PRIMARY,
                    font_style="Body",
                    role="medium",
                    shorten=False,
                    size_hint_x=0.58,
                    pos_hint={"center_y": 0.5},
                )
            )
            value_lbl.size_hint_x = 0.42
            row.add_widget(value_lbl)
            chev = MDIconButton(
                icon="chevron-right",
                theme_icon_color="Custom",
                icon_color=theme.TEXT_SECONDARY,
                size_hint=(None, None),
                size=(dp(32), dp(32)),
                pos_hint={"center_y": 0.5},
            )
            chev.bind(on_release=lambda *_: cb())
            row.add_widget(chev)
            return row

        self._profile_row_name_lbl = MDLabel(
            text="Guest",
            halign="right",
            theme_text_color="Custom",
            text_color=theme.TEXT_SECONDARY,
            font_style="Body",
            role="medium",
            pos_hint={"center_y": 0.5},
        )
        pin_val_lbl = MDLabel(
            text="•••••",
            halign="right",
            theme_text_color="Custom",
            text_color=theme.TEXT_SECONDARY,
            font_style="Body",
            role="medium",
            pos_hint={"center_y": 0.5},
        )
        acct_card.add_widget(_acct_row("account-outline", "Name", self._profile_row_name_lbl, lambda: self.go_to("login")))
        acct_card.add_widget(_acct_row("lock-outline", "PIN / Password", pin_val_lbl, lambda: self.go_to("login")))
        body.add_widget(acct_card)

        # Accessibility Settings Card
        acc_card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.08, 0.07, 0.18, 0.95),
            line_color=(0.24, 0.18, 0.42, 0.9),
            line_width=1,
            radius=[dp(16)],
            orientation="vertical",
            padding=(dp(14), dp(12)),
            spacing=dp(10),
            size_hint_y=None,
            height=dp(288),
        )
        acc_card.bind(minimum_height=acc_card.setter("height"))
        acc_hdr = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(28))
        acc_hdr.add_widget(
            MDIcon(
                icon="cog",
                theme_icon_color="Custom",
                icon_color=(0.75, 0.52, 1.0, 1.0),
                font_size=dp(20),
                size_hint=(None, None),
                size=(dp(24), dp(24)),
                pos_hint={"center_y": 0.5},
            )
        )
        acc_hdr.add_widget(
            MDLabel(
                text="Accessibility Settings",
                theme_text_color="Custom",
                text_color=(0.75, 0.52, 1.0, 1.0),
                bold=True,
                font_style="Title",
                role="medium",
                pos_hint={"center_y": 0.5},
            )
        )
        acc_card.add_widget(acc_hdr)

        def _make_row_text_stack(title: str, sub: str, row: BoxLayout) -> BoxLayout:
            txt = BoxLayout(orientation="vertical", spacing=dp(3), size_hint_y=None, pos_hint={"center_y": 0.5})
            txt.bind(minimum_height=txt.setter("height"))
            t_lbl = MDLabel(
                text=title,
                theme_text_color="Custom",
                text_color=theme.TEXT_PRIMARY,
                bold=True,
                font_style="Body",
                role="medium",
                halign="left",
                valign="top",
                size_hint=(1, None),
                height=dp(22),
            )
            t_lbl.bind(width=lambda inst, w: setattr(inst, "text_size", (max(dp(40), w), None)))
            t_lbl.bind(texture_size=lambda inst, ts: setattr(inst, "height", max(dp(22), ts[1] + dp(2))))
            s_lbl = MDLabel(
                text=sub,
                theme_text_color="Custom",
                text_color=theme.TEXT_SECONDARY,
                font_style="Body",
                role="small",
                halign="left",
                valign="top",
                size_hint=(1, None),
                height=dp(20),
            )
            s_lbl.bind(width=lambda inst, w: setattr(inst, "text_size", (max(dp(40), w), None)))
            s_lbl.bind(texture_size=lambda inst, ts: setattr(inst, "height", max(dp(18), ts[1] + dp(2))))
            txt.add_widget(t_lbl)
            txt.add_widget(s_lbl)
            txt.bind(height=lambda _inst, h: setattr(row, "height", max(dp(56), h + dp(10))))
            return txt

        def _toggle_row(icon_name: str, title: str, sub: str, switch_widget: MDSwitch) -> BoxLayout:
            row = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(56))
            row.add_widget(
                MDIcon(
                    icon=icon_name,
                    theme_icon_color="Custom",
                    icon_color=theme.TEXT_SECONDARY,
                    font_size=dp(20),
                    size_hint=(None, None),
                    size=(dp(24), dp(24)),
                    pos_hint={"center_y": 0.5},
                )
            )
            row.add_widget(_make_row_text_stack(title, sub, row))
            row.add_widget(switch_widget)
            return row

        self._voice_switch = MDSwitch(pos_hint={"center_y": 0.5})
        self._voice_switch.active = bool(self.coordinator.settings_mgr.settings.auto_speak_screen)
        self._voice_switch.bind(
            active=lambda _inst, val: self.coordinator.settings_mgr.update(auto_speak_screen=bool(val))
        )
        self._haptic_switch = MDSwitch(pos_hint={"center_y": 0.5})
        self._haptic_switch.active = bool(self.coordinator.settings_mgr.settings.vibration_enabled)
        self._haptic_switch.bind(
            active=lambda _inst, val: self.coordinator.settings_mgr.update(vibration_enabled=bool(val))
        )

        acc_card.add_widget(
            _toggle_row("volume-high", "Voice Feedback", "Get audio alerts for detected objects", self._voice_switch)
        )
        acc_card.add_widget(
            _toggle_row("vibrate", "Haptic Feedback", "Vibration alerts for important objects", self._haptic_switch)
        )

        def _nav_row(icon_name: str, title: str, sub: str, right_lbl: MDLabel | None, cb) -> BoxLayout:
            row = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(56))
            row.add_widget(
                MDIcon(
                    icon=icon_name,
                    theme_icon_color="Custom",
                    icon_color=theme.TEXT_SECONDARY,
                    font_size=dp(20),
                    size_hint=(None, None),
                    size=(dp(24), dp(24)),
                    pos_hint={"center_y": 0.5},
                )
            )
            row.add_widget(_make_row_text_stack(title, sub, row))
            if right_lbl is not None:
                row.add_widget(right_lbl)
            chev = MDIconButton(
                icon="chevron-right",
                theme_icon_color="Custom",
                icon_color=theme.TEXT_SECONDARY,
                size_hint=(None, None),
                size=(dp(32), dp(32)),
                pos_hint={"center_y": 0.5},
            )
            chev.bind(on_release=lambda *_: cb())
            row.add_widget(chev)
            return row

        self._profile_lang_lbl = MDLabel(
            text="English",
            halign="right",
            theme_text_color="Custom",
            text_color=(0.75, 0.52, 1.0, 1.0),
            bold=True,
            font_style="Body",
            role="medium",
            shorten=False,
            size_hint_x=None,
            width=dp(72),
            pos_hint={"center_y": 0.5},
        )
        acc_card.add_widget(
            _nav_row("format-size", "Text Size", "Adjust app text for better visibility", None, lambda: self.go_to("settings"))
        )
        acc_card.add_widget(
            _nav_row("translate", "Language", "Choose your preferred language", self._profile_lang_lbl, lambda: self.go_to("settings"))
        )
        body.add_widget(acc_card)

        # Info links card
        info_card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.08, 0.07, 0.18, 0.95),
            line_color=(0.24, 0.18, 0.42, 0.9),
            line_width=1,
            radius=[dp(16)],
            orientation="vertical",
            padding=(dp(14), dp(8)),
            spacing=dp(4),
            size_hint_y=None,
            height=dp(136),
        )
        for ic, lbl_text in (
            ("information-outline", "About VisionMate"),
            ("shield-check-outline", "Privacy & Data"),
            ("help-circle-outline", "Help & Support"),
        ):
            info_card.add_widget(
                _acct_row(
                    ic,
                    lbl_text,
                    MDLabel(text="", size_hint_x=None, width=dp(4)),
                    lambda: self.go_to("settings"),
                )
            )
        body.add_widget(info_card)

        # Sign Out button
        sign_out_btn = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.20, 0.06, 0.09, 0.95),
            line_color=theme.STATUS_DANGER,
            line_width=1.2,
            radius=[dp(14)],
            orientation="horizontal",
            padding=(dp(16), dp(10)),
            spacing=dp(10),
            size_hint_y=None,
            height=dp(50),
        )
        sign_out_btn.bind(on_release=lambda *_: self._logout())
        sign_out_btn.add_widget(
            MDIcon(
                icon="logout",
                theme_icon_color="Custom",
                icon_color=theme.STATUS_DANGER,
                font_size=dp(20),
                pos_hint={"center_y": 0.5},
            )
        )
        sign_out_btn.add_widget(
            MDLabel(
                text="Sign Out",
                theme_text_color="Custom",
                text_color=theme.STATUS_DANGER,
                bold=True,
                font_style="Title",
                role="small",
                pos_hint={"center_y": 0.5},
            )
        )
        body.add_widget(sign_out_btn)

        scroll.add_widget(body)
        root.add_widget(scroll)

        # Bottom navigation bar (Profile active)
        nav_bar = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.05, 0.04, 0.13, 0.96),
            line_color=(0.24, 0.18, 0.42, 0.8),
            line_width=1,
            radius=[dp(20), dp(20), 0, 0],
            orientation="horizontal",
            padding=(dp(14), dp(8)),
            spacing=dp(10),
            size_hint=(1, None),
            height=dp(72),
        )

        def _p_nav_item(icon_name: str, text: str, active: bool, cb) -> MDCard:
            item = MDCard(
                style="filled",
                theme_bg_color="Custom",
                md_bg_color=(0.42, 0.15, 0.85, 1.0) if active else (0, 0, 0, 0),
                radius=[dp(14)],
                orientation="vertical",
                padding=(dp(6), dp(4)),
                spacing=dp(2),
                size_hint_x=1 / 3,
            )
            item.bind(on_release=lambda *_: cb())
            item.add_widget(
                MDIcon(
                    icon=icon_name,
                    theme_icon_color="Custom",
                    icon_color=(1.0, 1.0, 1.0, 1.0) if active else (0.80, 0.82, 0.92, 1.0),
                    font_size=dp(22),
                    pos_hint={"center_x": 0.5},
                )
            )
            item.add_widget(
                MDLabel(
                    text=text,
                    halign="center",
                    theme_text_color="Custom",
                    text_color=(1.0, 1.0, 1.0, 1.0) if active else (0.80, 0.82, 0.92, 1.0),
                    bold=active,
                    font_style="Label",
                    role="small",
                    size_hint_y=None,
                    height=dp(16),
                )
            )
            return item

        nav_bar.add_widget(_p_nav_item("home-outline", "Home", False, self._show_landing))
        nav_bar.add_widget(_p_nav_item("account-outline", "Profile", True, lambda: None))
        nav_bar.add_widget(_p_nav_item("cog-outline", "Setting", False, lambda: self.go_to("settings")))
        root.add_widget(nav_bar)
        return root

    def _build_dashboard_view(self) -> FloatLayout:
        wrapper = FloatLayout()
        hero_path = get_asset_path("icons", "home_hero.jpg")
        if hero_path.exists():
            wrapper.add_widget(
                Image(
                    source=str(hero_path),
                    fit_mode="cover",
                    size_hint=(1, 1),
                    pos_hint={"x": 0, "y": 0},
                )
            )
            wrapper.add_widget(
                MDCard(
                    style="filled",
                    theme_bg_color="Custom",
                    md_bg_color=(0.04, 0.03, 0.11, 0.80),
                    radius=[0],
                    size_hint=(1, 1),
                    pos_hint={"x": 0, "y": 0},
                )
            )
        self._dash_backdrop = AnimatedVioletBackdrop(size_hint=(1, 1))
        self._dash_backdrop.opacity = 0.65
        wrapper.add_widget(self._dash_backdrop)

        root = BoxLayout(orientation="vertical", padding=(dp(14), dp(10), dp(14), 0), spacing=dp(10), size_hint=(1, 1))

        # Brand Top Bar matching Profile & Settings views
        top_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(44), spacing=dp(8))
        top_row.add_widget(
            MDIcon(
                icon="eye-outline",
                theme_icon_color="Custom",
                icon_color=(0.66, 0.35, 0.98, 1.0),
                font_size=dp(26),
                pos_hint={"center_y": 0.5},
            )
        )
        top_row.add_widget(
            MDLabel(
                text="[color=#FFFFFF]Vision[/color][color=#A855F7]Mate[/color]",
                markup=True,
                bold=True,
                font_style="Title",
                role="large",
                pos_hint={"center_y": 0.5},
            )
        )
        avatar_shortcut = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0, 0, 0, 0),
            radius=[dp(19)],
            size_hint=(None, None),
            size=(dp(38), dp(38)),
            pos_hint={"center_y": 0.5},
        )
        avatar_shortcut.bind(on_release=lambda *_: self._show_profile())
        self._dash_avatar = CircularAvatar(image_path=self._resolve_profile_avatar_path(), size_dp=34)
        avatar_shortcut.add_widget(self._dash_avatar)
        top_row.add_widget(avatar_shortcut)

        mic_btn = MDIconButton(
            icon="microphone",
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.ACCENT_AMBER,
            theme_icon_color="Custom",
            icon_color=theme.TEXT_DARK,
            size_hint=(None, None),
            size=(dp(40), dp(40)),
        )
        mic_btn.bind(on_release=lambda *_: self.trigger_quick_voice())
        top_row.add_widget(mic_btn)
        root.add_widget(top_row)

        # Purple-tinted Animated Hero Status Banner (matches Profile & Settings hero cards)
        banner = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.12, 0.06, 0.25, 0.95),
            line_color=(0.56, 0.30, 0.94, 0.90),
            line_width=1.4,
            radius=[dp(18)],
            size_hint_y=None,
            height=dp(120),
        )
        banner_float = FloatLayout(size_hint=(1, 1))
        self._dash_wave = AnimatedNeonWaveOverlay(
            wave_y_ratio=0.32,
            size_hint=(1, None),
            height=dp(28),
            pos_hint={"x": 0, "y": 0},
        )
        banner_float.add_widget(self._dash_wave)
        banner_col = BoxLayout(
            orientation="vertical",
            padding=(dp(14), dp(10), dp(14), dp(34)),
            spacing=dp(6),
            size_hint=(1, 1),
            pos_hint={"x": 0, "y": 0},
        )
        hdr_chip = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(20), spacing=dp(6))
        hdr_chip.add_widget(
            MDIcon(
                icon="auto-fix",
                theme_icon_color="Custom",
                icon_color=theme.ACCENT_VIOLET_GLOW,
                font_size=dp(15),
                size_hint=(None, None),
                size=(dp(18), dp(18)),
                pos_hint={"center_y": 0.5},
            )
        )
        hdr_chip.add_widget(
            MDLabel(
                text="ASSISTIVE DASHBOARD  •  HEY VISION",
                theme_text_color="Custom",
                text_color=(0.78, 0.62, 1.0, 1.0),
                bold=True,
                font_style="Label",
                role="small",
                shorten=False,
                pos_hint={"center_y": 0.5},
            )
        )
        banner_col.add_widget(hdr_chip)
        self._welcome_lbl = MDLabel(
            text="Ready to assist. Say 'What is in front of me?'",
            theme_text_color="Custom",
            text_color=theme.TEXT_PRIMARY,
            bold=True,
            font_style="Title",
            role="small",
            halign="left",
            valign="top",
            size_hint=(1, None),
            height=dp(44),
        )
        self._welcome_lbl.bind(width=lambda inst, w: setattr(inst, "text_size", (max(dp(40), w), None)))
        self._welcome_lbl.bind(texture_size=lambda inst, ts: setattr(inst, "height", max(dp(40), ts[1] + dp(4))))
        banner_col.add_widget(self._welcome_lbl)
        banner_float.add_widget(banner_col)
        banner.add_widget(banner_float)
        root.add_widget(banner)

        scroll = ScrollView(do_scroll_x=False)
        dash_col = BoxLayout(orientation="vertical", spacing=dp(12), size_hint_y=None, padding=(0, dp(4)))
        dash_col.bind(minimum_height=dash_col.setter("height"))

        grid = GridLayout(cols=2, spacing=dp(12), size_hint_y=None)
        grid.bind(minimum_height=grid.setter("height"))

        cards_spec = [
            ("Live Vision", "Detect objects & obstacles", "eye", theme.ACCENT_CYAN, lambda: self.go_to("live_detection")),
            ("Read Text (OCR)", "Books, labels & signs", "text-box-search", theme.ACCENT_AMBER, lambda: self.go_to("ocr")),
            ("Voice Assistant", "Hands-free commands", "microphone-message", theme.ACCENT_INDIGO, lambda: self.go_to("voice_assistant")),
            ("Find Object", "Locate lost items", "crosshairs-gps", theme.STATUS_SAFE, lambda: self.go_to("object_finder")),
            ("Navigation", "Doors, stairs & path", "compass", theme.ACCENT_CYAN, lambda: self.go_to("navigation")),
            ("Currency Scan", "Identify cash notes", "cash", theme.ACCENT_AMBER, lambda: self.go_to("currency")),
        ]

        for title, sub, icon, accent, cb in cards_spec:
            grid.add_widget(
                AccessibleCard(
                    title=title,
                    subtitle=sub,
                    icon=icon,
                    accent_color=accent,
                    on_activate=cb,
                )
            )
        dash_col.add_widget(grid)

        # Full-width balanced People & Faces card
        people_card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=theme.BG_SURFACE,
            line_color=(0.48, 0.32, 0.96, 0.85),
            line_width=1.2,
            radius=theme.CARD_RADIUS,
            orientation="horizontal",
            padding=(dp(14), dp(10)),
            spacing=dp(12),
            size_hint=(1, None),
            height=dp(76),
        )
        people_card.bind(on_release=lambda *_: self.go_to("people"))
        people_icon_box = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.14, 0.10, 0.34, 1.0),
            radius=[dp(14)],
            size_hint=(None, None),
            size=(dp(48), dp(48)),
            pos_hint={"center_y": 0.5},
        )
        pi_wrap = FloatLayout(size_hint=(1, 1))
        pi_wrap.add_widget(
            MDIcon(
                icon="account-group",
                theme_icon_color="Custom",
                icon_color=theme.ACCENT_VIOLET_GLOW,
                font_size=dp(26),
                pos_hint={"center_x": 0.5, "center_y": 0.5},
            )
        )
        people_icon_box.add_widget(pi_wrap)
        people_card.add_widget(people_icon_box)
        p_txt = BoxLayout(orientation="vertical", spacing=dp(2), size_hint_y=None, height=dp(44), pos_hint={"center_y": 0.5})
        p_txt.add_widget(
            MDLabel(
                text="People & Faces",
                theme_text_color="Custom",
                text_color=theme.TEXT_PRIMARY,
                bold=True,
                font_style="Title",
                role="medium",
                size_hint_y=None,
                height=dp(24),
            )
        )
        p_txt.add_widget(
            MDLabel(
                text="Live camera count & consent-based contact recognition",
                theme_text_color="Custom",
                text_color=theme.TEXT_SECONDARY,
                font_style="Body",
                role="small",
                size_hint_y=None,
                height=dp(18),
            )
        )
        people_card.add_widget(p_txt)
        people_card.add_widget(
            MDIcon(
                icon="chevron-right",
                theme_icon_color="Custom",
                icon_color=theme.ACCENT_VIOLET_GLOW,
                font_size=dp(24),
                pos_hint={"center_y": 0.5},
            )
        )
        dash_col.add_widget(people_card)

        # Unique full-width Left-to-Right Emergency SOS Banner
        sos_card = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.24, 0.04, 0.08, 0.96),
            line_color=(0.98, 0.30, 0.30, 0.95),
            line_width=1.8,
            radius=[dp(20)],
            orientation="horizontal",
            padding=(dp(12), dp(12)),
            spacing=dp(10),
            size_hint=(1, None),
            height=dp(106),
        )
        sos_card.bind(on_release=lambda *_: self.go_to("emergency"))
        sos_badge = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.94, 0.22, 0.24, 1.0),
            line_color=(1.0, 0.65, 0.65, 0.9),
            line_width=1.4,
            radius=[dp(22)],
            size_hint=(None, None),
            size=(dp(44), dp(44)),
            pos_hint={"center_y": 0.5},
        )
        sb_wrap = FloatLayout(size_hint=(1, 1))
        sb_wrap.add_widget(
            MDIcon(
                icon="alert-octagon",
                theme_icon_color="Custom",
                icon_color=(1.0, 1.0, 1.0, 1.0),
                font_size=dp(24),
                pos_hint={"center_x": 0.5, "center_y": 0.5},
            )
        )
        sos_badge.add_widget(sb_wrap)
        sos_card.add_widget(sos_badge)

        sos_txt = BoxLayout(orientation="vertical", spacing=dp(4), size_hint_y=None, pos_hint={"center_y": 0.5})
        sos_txt.bind(minimum_height=sos_txt.setter("height"))
        sos_title_lbl = MDLabel(
            text="EMERGENCY SOS",
            theme_text_color="Custom",
            text_color=(1.0, 1.0, 1.0, 1.0),
            bold=True,
            font_style="Title",
            role="medium",
            shorten=False,
            halign="left",
            valign="top",
            size_hint=(1, None),
            height=dp(24),
        )
        sos_title_lbl.bind(width=lambda inst, w: setattr(inst, "text_size", (max(dp(40), w), None)))
        sos_title_lbl.bind(texture_size=lambda inst, ts: setattr(inst, "height", max(dp(24), ts[1] + dp(2))))
        sos_txt.add_widget(sos_title_lbl)
        sos_sub_lbl = MDLabel(
            text="Instant alert, GPS location & auto-call trusted contact",
            theme_text_color="Custom",
            text_color=(1.0, 0.78, 0.78, 1.0),
            font_style="Body",
            role="small",
            halign="left",
            valign="top",
            size_hint=(1, None),
            height=dp(36),
        )
        sos_sub_lbl.bind(width=lambda inst, w: setattr(inst, "text_size", (max(dp(40), w), None)))
        sos_sub_lbl.bind(texture_size=lambda inst, ts: setattr(inst, "height", max(dp(30), ts[1] + dp(4))))
        sos_txt.add_widget(sos_sub_lbl)
        sos_txt.bind(height=lambda _inst, h: setattr(sos_card, "height", max(dp(104), h + dp(26))))
        sos_card.add_widget(sos_txt)

        sos_pill = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.94, 0.24, 0.24, 1.0),
            radius=[dp(14)],
            padding=(dp(10), dp(6)),
            spacing=dp(6),
            orientation="horizontal",
            size_hint=(None, None),
            size=(dp(84), dp(38)),
            pos_hint={"center_y": 0.5},
        )
        sos_pill.add_widget(
            MDIcon(
                icon="phone-alert",
                theme_icon_color="Custom",
                icon_color=(1.0, 1.0, 1.0, 1.0),
                font_size=dp(16),
                size_hint=(None, None),
                size=(dp(18), dp(18)),
                pos_hint={"center_y": 0.5},
            )
        )
        sos_pill.add_widget(
            MDLabel(
                text="SOS",
                theme_text_color="Custom",
                text_color=(1.0, 1.0, 1.0, 1.0),
                bold=True,
                font_style="Label",
                role="medium",
                shorten=False,
                halign="center",
                size_hint=(None, None),
                size=(dp(38), dp(22)),
                pos_hint={"center_y": 0.5},
            )
        )
        sos_card.add_widget(sos_pill)
        self._sos_banner_card = sos_card
        dash_col.add_widget(sos_card)

        scroll.add_widget(dash_col)
        root.add_widget(scroll)
        root.add_widget(self.build_voice_footer())
        root.add_widget(self._build_bottom_navbar("home", lambda: self._show_landing(announce=True)))
        wrapper.add_widget(root)
        return wrapper

    def _build_bottom_navbar(self, active_tab: str, home_cb) -> MDCard:
        nav_bar = MDCard(
            style="filled",
            theme_bg_color="Custom",
            md_bg_color=(0.05, 0.04, 0.13, 0.96),
            line_color=(0.24, 0.18, 0.42, 0.8),
            line_width=1,
            radius=[dp(20), dp(20), 0, 0],
            orientation="horizontal",
            padding=(dp(14), dp(8)),
            spacing=dp(10),
            size_hint=(1, None),
            height=dp(72),
        )

        def _item(icon_name: str, text: str, active: bool, cb) -> MDCard:
            card = MDCard(
                style="filled",
                theme_bg_color="Custom",
                md_bg_color=(0.42, 0.15, 0.85, 1.0) if active else (0, 0, 0, 0),
                radius=[dp(14)],
                orientation="vertical",
                padding=(dp(6), dp(4)),
                spacing=dp(2),
                size_hint_x=1 / 3,
            )
            card.bind(on_release=lambda *_: cb())
            card.add_widget(
                MDIcon(
                    icon=icon_name,
                    theme_icon_color="Custom",
                    icon_color=(1.0, 1.0, 1.0, 1.0) if active else (0.80, 0.82, 0.92, 1.0),
                    font_size=dp(22),
                    pos_hint={"center_x": 0.5},
                )
            )
            card.add_widget(
                MDLabel(
                    text=text,
                    halign="center",
                    theme_text_color="Custom",
                    text_color=(1.0, 1.0, 1.0, 1.0) if active else (0.80, 0.82, 0.92, 1.0),
                    bold=active,
                    font_style="Label",
                    role="small",
                    size_hint_y=None,
                    height=dp(16),
                )
            )
            return card

        nav_bar.add_widget(_item("home-outline", "Home", active_tab == "home", home_cb))
        nav_bar.add_widget(_item("account-outline", "Profile", active_tab == "profile", self._show_profile))
        nav_bar.add_widget(_item("cog-outline", "Setting", active_tab == "setting", lambda: self.go_to("settings")))
        return nav_bar

    def _start_view_animations(self, active_view: str) -> None:
        self._stop_all_animations()
        if active_view == "landing":
            if self._landing_hero_img is not None:
                anim = (
                    Animation(pos_hint={"x": -0.04, "y": -0.02}, size_hint=(1.08, 1.08), duration=7.5, t="in_out_sine")
                    + Animation(pos_hint={"x": 0.0, "y": 0.0}, size_hint=(1.02, 1.02), duration=7.5, t="in_out_sine")
                )
                anim.repeat = True
                anim.start(self._landing_hero_img)
            if self._landing_ar is not None:
                self._landing_ar.start()
            for idx, (pill, base_top) in enumerate(self._landing_pills):
                bob = (
                    Animation(pos_hint={"right": 0.94, "top": base_top + 0.012}, duration=1.8 + idx * 0.25, t="in_out_sine")
                    + Animation(pos_hint={"right": 0.94, "top": base_top - 0.008}, duration=1.8 + idx * 0.25, t="in_out_sine")
                )
                bob.repeat = True
                bob.start(pill)
            if self._continue_btn is not None:
                glow = (
                    Animation(md_bg_color=(0.56, 0.22, 0.96, 0.98), duration=1.3, t="in_out_sine")
                    + Animation(md_bg_color=(0.42, 0.14, 0.84, 0.94), duration=1.3, t="in_out_sine")
                )
                glow.repeat = True
                glow.start(self._continue_btn)
        elif active_view == "profile":
            if self._profile_wave is not None:
                self._profile_wave.start()
        elif active_view == "dashboard":
            if self._dash_backdrop is not None:
                self._dash_backdrop.start()
            if self._dash_wave is not None:
                self._dash_wave.start()
            if self._sos_banner_card is not None:
                pulse = (
                    Animation(md_bg_color=(0.34, 0.05, 0.10, 0.98), line_color=(1.0, 0.45, 0.32, 1.0), duration=1.1, t="in_out_sine")
                    + Animation(md_bg_color=(0.22, 0.04, 0.08, 0.94), line_color=(0.94, 0.24, 0.26, 0.85), duration=1.1, t="in_out_sine")
                )
                pulse.repeat = True
                pulse.start(self._sos_banner_card)

    def _stop_all_animations(self) -> None:
        if self._landing_hero_img is not None:
            Animation.cancel_all(self._landing_hero_img)
        if self._landing_ar is not None:
            self._landing_ar.stop()
        for pill, _ in self._landing_pills:
            Animation.cancel_all(pill)
        if self._continue_btn is not None:
            Animation.cancel_all(self._continue_btn)
        if self._profile_wave is not None:
            self._profile_wave.stop()
        if self._dash_backdrop is not None:
            self._dash_backdrop.stop()
        if self._dash_wave is not None:
            self._dash_wave.stop()
        if self._sos_banner_card is not None:
            Animation.cancel_all(self._sos_banner_card)

    def request_landing(self) -> None:
        """Ensure the next entry to Home shows the Welcome landing view first."""
        self._show_landing_next = True

    def request_profile(self) -> None:
        """Ensure the next entry to Home opens the Profile view directly."""
        self._show_profile_next = True

    def _welcome_user_speech(self) -> str:
        user = (self.coordinator.settings_mgr.settings.active_user or "").strip() or "Guest"
        return f"Welcome {user} to VisionMate. Tap to continue."

    def _show_landing(self, announce: bool = True) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        if self._view_sm is not None:
            self._view_sm.current = "landing"
        self._start_view_animations("landing")
        if announce and self.coordinator.settings_mgr.settings.auto_speak_screen:
            self.coordinator.speak(
                self._welcome_user_speech(),
                priority=SpeechPriority.HIGH,
                interrupt=True,
            )

    def _show_dashboard(self, announce: bool = True) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        if self._view_sm is not None:
            self._view_sm.current = "dashboard"
        self._start_view_animations("dashboard")
        if announce and self.coordinator.settings_mgr.settings.auto_speak_screen:
            self.coordinator.speak(
                "Home dashboard. Choose a feature card or tap Speak Command at the bottom.",
                priority=SpeechPriority.HIGH,
                interrupt=True,
            )

    def _show_profile(self, announce: bool = True) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        self._sync_profile_fields()
        if self._view_sm is not None:
            self._view_sm.current = "profile"
        self._start_view_animations("profile")
        if announce and self.coordinator.settings_mgr.settings.auto_speak_screen:
            self.coordinator.speak(
                "My Profile. Tap your photo to change it, or manage accessibility preferences.",
                priority=SpeechPriority.HIGH,
                interrupt=True,
            )

    def _resolve_profile_avatar_path(self) -> str:
        custom = (self.coordinator.settings_mgr.settings.profile_photo_path or "").strip()
        if custom and Path(custom).exists():
            return custom
        default_avatar = get_asset_path("images", "profile_avatar.jpg")
        if default_avatar.exists():
            return str(default_avatar)
        hero = get_asset_path("icons", "home_hero.jpg")
        return str(hero) if hero.exists() else ""

    def _pick_profile_photo(self) -> None:
        import time
        from kivy.clock import Clock

        if self._picking_photo:
            return
        self._picking_photo = True
        if self._profile_sub_lbl is not None:
            self._profile_sub_lbl.text = "Opening gallery..."
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        self.coordinator.speak("Choose a profile photo from your gallery.", priority=SpeechPriority.HIGH, interrupt=True)
        data_dir = get_app_data_dir()
        user = (self.coordinator.settings_mgr.settings.active_user or "guest").strip().lower()
        safe_user = "".join(ch for ch in user if ch.isalnum() or ch in ("_", "-")) or "guest"
        dest_path = data_dir / f"profile_avatar_{safe_user}_{int(time.time() * 1000)}.jpg"

        def _reset_guard(_dt: float) -> None:
            self._picking_photo = False

        guard_ev = Clock.schedule_once(_reset_guard, 90.0)

        def _on_selected(saved_path: Path) -> None:
            def _apply(_dt: float) -> None:
                guard_ev.cancel()
                self._picking_photo = False
                for old_p in data_dir.glob(f"profile_avatar_{safe_user}*.jpg"):
                    if old_p != saved_path:
                        try:
                            old_p.unlink(missing_ok=True)
                        except Exception:
                            pass
                self.coordinator.settings_mgr.update(profile_photo_path=str(saved_path))
                if self._profile_avatar is not None:
                    self._profile_avatar.set_image(str(saved_path))
                if self._dash_avatar is not None:
                    self._dash_avatar.set_image(str(saved_path))
                if self._profile_sub_lbl is not None:
                    self._profile_sub_lbl.text = "Profile photo updated!"
                self.coordinator.haptics.vibrate(HapticPattern.SUCCESS)
                self.coordinator.speak("Profile photo updated.", priority=SpeechPriority.HIGH, interrupt=True)

            Clock.schedule_once(_apply, 0)

        def _on_err(msg: str) -> None:
            def _clear(_dt: float) -> None:
                guard_ev.cancel()
                self._picking_photo = False
                if self._profile_sub_lbl is not None:
                    self._profile_sub_lbl.text = msg[:42] if msg else "VisionMate User • Tap photo"
                self.coordinator.speak(msg, priority=SpeechPriority.NORMAL)

            Clock.schedule_once(_clear, 0)

        pick_profile_photo_async(dest_path, on_selected=_on_selected, on_error=_on_err)

    def _sync_profile_fields(self) -> None:
        s = self.coordinator.settings_mgr.settings
        user = s.active_user or "Guest"
        if self._profile_avatar is not None:
            self._profile_avatar.set_image(self._resolve_profile_avatar_path())
        if self._dash_avatar is not None:
            self._dash_avatar.set_image(self._resolve_profile_avatar_path())
        if self._profile_name_lbl is not None:
            self._profile_name_lbl.text = user
        if self._profile_row_name_lbl is not None:
            self._profile_row_name_lbl.text = user
        if self._profile_lang_lbl is not None:
            self._profile_lang_lbl.text = "Hindi" if "hi" in (s.language or "").lower() else "English"
        if self._voice_switch is not None:
            self._voice_switch.active = bool(s.auto_speak_screen)
        if self._haptic_switch is not None:
            self._haptic_switch.active = bool(s.vibration_enabled)

    def on_enter(self, *_args) -> None:
        self._sync_profile_fields()
        user = self.coordinator.settings_mgr.settings.active_user or "Friend"
        self.set_status_message(f"Hello {user}. Say 'Hey Vision' or 'Speak' to enable Voice Assistant.")

        show_profile = self._show_profile_next
        self._show_profile_next = False
        show_landing = self._show_landing_next and not show_profile
        if not show_profile:
            self._show_landing_next = False

        if show_profile:
            active_sub = "profile"
        elif show_landing:
            active_sub = "landing"
        else:
            active_sub = "dashboard"

        if self._view_sm is not None:
            self._view_sm.current = active_sub
        self._start_view_animations(active_sub)

        super().on_enter(*_args)
        if not self.coordinator.consume_suppress_screen_intro():
            if show_profile:
                if self.coordinator.settings_mgr.settings.auto_speak_screen:
                    self.coordinator.speak(
                        "My Profile. Tap your photo to change it, or manage accessibility preferences.",
                        priority=SpeechPriority.HIGH,
                        interrupt=True,
                    )
            elif show_landing:
                self.coordinator.speak(
                    self._welcome_user_speech(),
                    priority=SpeechPriority.HIGH,
                    interrupt=True,
                )
            elif self.coordinator.settings_mgr.settings.auto_speak_screen:
                self.coordinator.speak(
                    "Home dashboard. Choose a feature card or tap Speak Command at the bottom.",
                    priority=SpeechPriority.HIGH,
                    interrupt=True,
                )

    def on_leave(self, *_args) -> None:
        self._stop_all_animations()
        super().on_leave(*_args)

    def set_status_message(self, message: str) -> None:
        if self._welcome_lbl:
            self._welcome_lbl.text = message

    def _logout(self) -> None:
        self.coordinator.haptics.vibrate(HapticPattern.TAP)
        self._show_landing_next = True
        self.coordinator.logout()
        self.app_ref.navigate_to("login")

    def _quick_currency(self) -> None:
        self.set_status_message("Opening camera to scan currency note...")
        self.coordinator.speak("Scanning currency note. Hold steady.", priority=SpeechPriority.HIGH, interrupt=True)

        def _worker() -> None:
            from kivy.clock import Clock

            res = self.coordinator.recognize_currency_from_frame()
            Clock.schedule_once(lambda _dt: self.set_status_message(res.spoken_message))

        import threading

        threading.Thread(target=_worker, daemon=True).start()

    def _quick_faces(self) -> None:
        self.set_status_message("Opening camera to check people nearby...")
        self.coordinator.speak("Checking people around you.", priority=SpeechPriority.HIGH, interrupt=True)

        def _worker() -> None:
            from kivy.clock import Clock

            res = self.coordinator.analyze_faces_from_frame()
            Clock.schedule_once(lambda _dt: self.set_status_message(res.spoken_summary))

        import threading

        threading.Thread(target=_worker, daemon=True).start()
