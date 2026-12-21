"""Cross-platform helpers for Android vs Desktop paths and runtime permissions."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Callable

_ACTIVE_PICKER_CALLBACKS: set[object] = set()


def is_android() -> bool:
    """Return True when running inside an Android python-for-android runtime."""
    if "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ:
        return True
    try:
        from kivy.utils import platform  # type: ignore

        return platform == "android"
    except Exception:
        return False


def get_project_root() -> Path:
    """Return the root directory of the VisionMate package/repo."""
    return Path(__file__).resolve().parent.parent.parent


def get_asset_path(*parts: str) -> Path:
    """Resolve an asset file path relative to the project assets directory."""
    return get_project_root() / "assets" / Path(*parts)


def get_app_data_dir() -> Path:
    """Return a writable directory for user settings, contacts, and logs."""
    if is_android():
        try:
            from android.storage import app_storage_path  # type: ignore

            base = Path(app_storage_path()) / "visionmate_data"
            base.mkdir(parents=True, exist_ok=True)
            return base
        except Exception:
            pass

    env_dir = os.environ.get("VISIONMATE_DATA_DIR")
    if env_dir:
        base = Path(env_dir)
    else:
        base = Path.home() / ".visionmate"
    base.mkdir(parents=True, exist_ok=True)
    return base


def run_on_android_ui_thread(func: Callable[[], object], wait: bool = False, timeout: float = 8.0):
    """Run *func* on Android's main UI Looper thread (with APK PathClassLoader).

    When *wait* is True, blocks the calling worker thread until completion (unless
    already on the main Looper thread, in which case *func* runs directly).
    Returns the result of *func* (or raises any exception raised inside *func* when *wait* is True).
    """
    if not is_android():
        return func()

    try:
        from jnius import autoclass  # type: ignore

        Looper = autoclass("android.os.Looper")
        if Looper.myLooper() == Looper.getMainLooper():
            return func()
    except Exception:
        pass

    import threading
    from android.runnable import run_on_ui_thread  # type: ignore

    if not wait:
        @run_on_ui_thread
        def _fire_and_forget() -> None:
            func()

        _fire_and_forget()
        return None

    done = threading.Event()
    box: dict[str, object] = {}

    @run_on_ui_thread
    def _run_sync() -> None:
        try:
            box["result"] = func()
        except BaseException as exc:
            box["error"] = exc
        finally:
            done.set()

    _run_sync()
    if not done.wait(timeout=timeout):
        raise TimeoutError(f"Android UI thread task timed out after {timeout:.1f}s")
    if "error" in box:
        raise box["error"]  # type: ignore[misc]
    return box.get("result")


def has_android_permission(permission_name: str) -> bool:
    """Return True if *permission_name* (e.g. CALL_PHONE) is granted on Android."""
    if not is_android():
        return True
    try:
        from android.permissions import Permission, check_permission  # type: ignore

        perm = getattr(Permission, permission_name, f"android.permission.{permission_name}")
        return bool(check_permission(perm))
    except Exception:
        return False


def request_android_permissions(callback: Callable[[bool], None] | None = None) -> bool:
    """Request runtime Android permissions for camera, mic, vibration, GPS, SMS, and calls.

    Returns True immediately on non-Android platforms.
    """
    if not is_android():
        if callback:
            callback(True)
        return True

    try:
        from android.permissions import Permission, request_permissions  # type: ignore

        perms = [
            Permission.CAMERA,
            Permission.RECORD_AUDIO,
            Permission.VIBRATE,
            Permission.ACCESS_FINE_LOCATION,
            Permission.ACCESS_COARSE_LOCATION,
            Permission.SEND_SMS,
            Permission.CALL_PHONE,
            Permission.INTERNET,
        ]

        def _on_result(_permissions: list[str], grants: list[bool]) -> None:
            if callback:
                callback(all(grants))

        request_permissions(perms, _on_result)
        return True
    except Exception:
        if callback:
            callback(False)
        return False


def _save_square_profile_photo(src_path: Path, dest_path: Path, size: int = 512) -> Path:
    """Center-crop and EXIF-orient a selected photo into a clean square JPEG."""
    from PIL import Image as PILImage, ImageOps

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with PILImage.open(src_path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            w, h = im.size
            side = min(w, h)
            left = (w - side) // 2
            top = (h - side) // 2
            cropped = im.crop((left, top, left + side, top + side)).resize((size, size), PILImage.Resampling.LANCZOS)
            cropped.save(dest_path, format="JPEG", quality=92)
        return dest_path
    except Exception:
        if is_android():
            # Fallback for Android-native formats (e.g. HEIC) via BitmapFactory
            from jnius import autoclass  # type: ignore

            BitmapFactory = autoclass("android.graphics.BitmapFactory")
            Bitmap = autoclass("android.graphics.Bitmap")
            CompressFormat = autoclass("android.graphics.Bitmap$CompressFormat")
            FileOutputStream = autoclass("java.io.FileOutputStream")
            bmp = BitmapFactory.decodeFile(str(src_path))
            if bmp is not None:
                bw, bh = int(bmp.getWidth()), int(bmp.getHeight())
                side = min(bw, bh)
                x0 = max(0, (bw - side) // 2)
                y0 = max(0, (bh - side) // 2)
                sq = Bitmap.createBitmap(bmp, x0, y0, side, side)
                scaled = Bitmap.createScaledBitmap(sq, size, size, True)
                fos = FileOutputStream(str(dest_path))
                try:
                    scaled.compress(CompressFormat.JPEG, 92, fos)
                    fos.flush()
                finally:
                    fos.close()
                return dest_path
        raise


def _save_android_uri_square_photo(act, uri, dest_path: Path, size: int = 512) -> Path:
    """Decode an Android content:// URI directly via BitmapFactory + ExifInterface into a square JPEG."""
    from jnius import autoclass  # type: ignore

    BitmapFactory = autoclass("android.graphics.BitmapFactory")
    BitmapOptions = autoclass("android.graphics.BitmapFactory$Options")
    Bitmap = autoclass("android.graphics.Bitmap")
    CompressFormat = autoclass("android.graphics.Bitmap$CompressFormat")
    Matrix = autoclass("android.graphics.Matrix")
    FileOutputStream = autoclass("java.io.FileOutputStream")

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    resolver = act.getContentResolver()

    # 1. Inspect bounds first so huge camera images downsample cleanly without OOM
    in_sample = 1
    try:
        bounds_stream = resolver.openInputStream(uri)
        if bounds_stream is not None:
            try:
                opts_bounds = BitmapOptions()
                opts_bounds.inJustDecodeBounds = True
                BitmapFactory.decodeStream(bounds_stream, None, opts_bounds)
                ow, oh = int(opts_bounds.outWidth), int(opts_bounds.outHeight)
                if ow > 0 and oh > 0:
                    while (ow // in_sample) > size * 3 and (oh // in_sample) > size * 3:
                        in_sample *= 2
            finally:
                try:
                    bounds_stream.close()
                except Exception:
                    pass
    except Exception:
        in_sample = 1

    # 2. Decode sampled Bitmap directly from URI InputStream
    bmp = None
    decode_stream = resolver.openInputStream(uri)
    if decode_stream is not None:
        try:
            opts = BitmapOptions()
            opts.inSampleSize = in_sample
            bmp = BitmapFactory.decodeStream(decode_stream, None, opts)
        finally:
            try:
                decode_stream.close()
            except Exception:
                pass

    if bmp is None:
        try:
            Media = autoclass("android.provider.MediaStore$Images$Media")
            bmp = Media.getBitmap(resolver, uri)
        except Exception:
            bmp = None

    if bmp is None:
        raise ValueError("Unsupported or unreadable gallery image.")

    # 3. Read EXIF orientation safely (Android API 24+)
    rot_deg = 0.0
    try:
        ExifInterface = autoclass("android.media.ExifInterface")
        exif_stream = resolver.openInputStream(uri)
        if exif_stream is not None:
            try:
                exif = ExifInterface(exif_stream)
                ori = int(exif.getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL))
                if ori == int(ExifInterface.ORIENTATION_ROTATE_90):
                    rot_deg = 90.0
                elif ori == int(ExifInterface.ORIENTATION_ROTATE_180):
                    rot_deg = 180.0
                elif ori == int(ExifInterface.ORIENTATION_ROTATE_270):
                    rot_deg = 270.0
            finally:
                try:
                    exif_stream.close()
                except Exception:
                    pass
    except Exception:
        rot_deg = 0.0

    # 4. Rotate if needed, center-crop square, and scale to 512x512 JPEG
    if rot_deg != 0.0:
        mat = Matrix()
        mat.postRotate(rot_deg)
        rotated = Bitmap.createBitmap(bmp, 0, 0, int(bmp.getWidth()), int(bmp.getHeight()), mat, True)
        if rotated is not None and rotated != bmp:
            bmp.recycle()
            bmp = rotated

    bw, bh = int(bmp.getWidth()), int(bmp.getHeight())
    side = min(bw, bh)
    x0 = max(0, (bw - side) // 2)
    y0 = max(0, (bh - side) // 2)
    cropped = Bitmap.createBitmap(bmp, x0, y0, side, side)
    scaled = Bitmap.createScaledBitmap(cropped, size, size, True)
    if cropped != bmp:
        bmp.recycle()
    if scaled != cropped:
        cropped.recycle()

    fos = FileOutputStream(str(dest_path))
    try:
        ok = bool(scaled.compress(CompressFormat.JPEG, 92, fos))
        fos.flush()
    finally:
        fos.close()
        scaled.recycle()

    if not ok or not dest_path.exists() or dest_path.stat().st_size == 0:
        raise IOError("Failed writing compressed profile JPEG.")
    return dest_path


def pick_profile_photo_async(
    dest_path: Path,
    on_selected: Callable[[Path], None],
    on_error: Callable[[str], None] | None = None,
) -> None:
    """Open native Android gallery picker or desktop file dialog and save square avatar."""
    if is_android():
        def _launch_picker() -> None:
            from android import activity  # type: ignore
            from jnius import autoclass  # type: ignore

            Intent = autoclass("android.content.Intent")
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            act = PythonActivity.mActivity
            if act is None:
                if on_error:
                    on_error("Android activity unavailable.")
                return

            req_code = 4098

            def _on_result(request_code: int, result_code: int, data) -> None:
                if request_code != req_code:
                    return
                _ACTIVE_PICKER_CALLBACKS.discard(_on_result)
                try:
                    activity.unbind(on_activity_result=_on_result)
                except Exception:
                    pass
                try:
                    # Android Activity.RESULT_CANCELED == 0
                    if int(result_code) == 0 or data is None:
                        if on_error:
                            on_error("Photo selection cancelled.")
                        return
                    uri = data.getData()
                    if uri is None:
                        clip = data.getClipData()
                        if clip is not None and int(clip.getItemCount()) > 0:
                            uri = clip.getItemAt(0).getUri()
                    if uri is None:
                        if on_error:
                            on_error("No photo returned by gallery.")
                        return

                    saved = _save_android_uri_square_photo(act, uri, dest_path)
                    on_selected(saved)
                except Exception as exc:
                    if on_error:
                        on_error(f"Could not save photo: {exc}")

            _ACTIVE_PICKER_CALLBACKS.add(_on_result)
            activity.bind(on_activity_result=_on_result)
            intent = Intent(Intent.ACTION_GET_CONTENT)
            intent.setType("image/*")
            intent.addCategory(Intent.CATEGORY_OPENABLE)
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            try:
                chooser = Intent.createChooser(intent, "Select Profile Photo")
                chooser.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                act.startActivityForResult(chooser, req_code)
            except Exception:
                act.startActivityForResult(intent, req_code)

        run_on_android_ui_thread(_launch_picker, wait=False)
        return

    import subprocess
    import sys
    import threading

    def _desktop_pick() -> None:
        try:
            chosen = ""
            try:
                # Run tkinter file dialog in a short-lived subprocess to avoid SDL2/Tcl thread conflicts
                script = (
                    "import tkinter as tk; from tkinter import filedialog; "
                    "r = tk.Tk(); r.withdraw(); r.attributes('-topmost', True); "
                    "p = filedialog.askopenfilename(title='Choose Profile Photo', "
                    "filetypes=[('Image Files', '*.png *.jpg *.jpeg *.webp *.bmp')]); "
                    "print(p or ''); r.destroy()"
                )
                proc = subprocess.run(
                    [sys.executable, "-c", script],
                    capture_output=True,
                    text=True,
                    timeout=180,
                )
                if proc.returncode == 0:
                    chosen = proc.stdout.strip().splitlines()[-1].strip() if proc.stdout.strip() else ""
            except Exception:
                from plyer import filechooser  # type: ignore

                res = filechooser.open_file(title="Choose Profile Photo", filters=[("Images", "*.png", "*.jpg", "*.jpeg")])
                chosen = res[0] if res else ""

            if not chosen:
                if on_error:
                    on_error("Photo selection cancelled.")
                return
            saved = _save_square_profile_photo(Path(chosen), dest_path)
            on_selected(saved)
        except Exception as exc:
            if on_error:
                on_error(f"Could not open image: {exc}")

    threading.Thread(target=_desktop_pick, name="VisionMatePhotoPicker", daemon=True).start()
