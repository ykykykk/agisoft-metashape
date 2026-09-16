# -*- coding: utf-8 -*-
# Export COLMAP with parallel masks/: undistorted images in images/ (ALWAYS JPG),
# binary masks in masks/ (file names EXACTLY match images/, including extension).
# In COLMAP images.bin, the image file names' extension can be set via UI (jpg/png).
import os, shutil, struct, math
import Metashape
from PySide2 import QtGui, QtCore, QtWidgets

# ========================= 版本校验 =========================
compatible_major_version = "2.1"
found_major_version = ".".join(Metashape.app.version.split('.')[:2])
if found_major_version != compatible_major_version:
    raise Exception("Incompatible Metashape version: {} != {}".format(found_major_version, compatible_major_version))

# ========================= 基本写入工具 =========================
d64 = lambda x: bytes(struct.pack("d", x))
u8  = lambda x: x.to_bytes(1, "little", signed=(x < 0))
u32 = lambda x: x.to_bytes(4, "little", signed=(x < 0))
u64 = lambda x: x.to_bytes(8, "little", signed=(x < 0))
bstr = lambda x: bytes((x + "\0"), "utf-8")

# ========================= 数学与工具 =========================
def matrix_to_quat(m):
    tr = m[0,0] + m[1,1] + m[2,2]
    if tr > 0:
        s = 2 * math.sqrt(tr + 1)
        return Metashape.Vector([(m[2,1]-m[1,2])/s, (m[0,2]-m[2,0])/s, (m[1,0]-m[0,1])/s, 0.25*s])
    if (m[0,0] > m[1,1]) and (m[0,0] > m[2,2]):
        s = 2 * math.sqrt(1 + m[0,0] - m[1,1] - m[2,2])
        return Metashape.Vector([0.25*s, (m[0,1]+m[1,0])/s, (m[0,2]+m[2,0])/s, (m[2,1]-m[1,2])/s])
    if m[1,1] > m[2,2]:
        s = 2 * math.sqrt(1 + m[1,1] - m[0,0] - m[2,2])
        return Metashape.Vector([(m[0,1]+m[1,0])/s, 0.25*s, (m[1,2]+m[2,1])/s, (m[0,2]-m[2,0])/s])
    s = 2 * math.sqrt(1 + m[2,2] - m[0,0] - m[1,1])
    return Metashape.Vector([(m[0,2]+m[2,0])/s, (m[1,2]+m[2,1])/s, 0.25*s, (m[1,0]-m[0,1])/s])

def get_camera_name(cam):
    # 原始相机名（含其原始扩展名，如果没有则用照片路径的扩展名）
    name = cam.label
    ext = os.path.splitext(name)
    if (len(ext[1]) == 0):
        name = ext[0] + os.path.splitext(cam.photo.path)[1]
    return name

def swap_ext(filename, new_ext):
    # new_ext 可为 "jpg"/"png"/".jpg"/".png"
    ext = new_ext.lower()
    if not ext.startswith("."):
        ext = "." + ext
    base = os.path.splitext(filename)[0]
    return base + ext

def clean_dir(folder, confirm_deletion):
    if os.path.exists(folder):
        if confirm_deletion:
            ok = Metashape.app.getBool('Folder "' + folder + '" will be deleted.\nAre you sure you want to continue?')
            if not ok:
                return False
        shutil.rmtree(folder)
    os.mkdir(folder)
    return True

def build_dir_structure(folder, confirm_deletion):
    if not os.path.exists(folder):
        os.makedirs(folder)
    if not clean_dir(folder + "images/", confirm_deletion):
        return False
    if not clean_dir(folder + "masks/", confirm_deletion):
        return False
    if not clean_dir(folder + "sparse/", confirm_deletion):
        return False
    os.makedirs(folder + "sparse/0/")
    return True

def get_chunk_dirs(folder, params):
    doc = Metashape.app.document
    chunk_name_stats, chunk_names = {}, {}
    initial_chunk_selected = doc.chunk.selected
    doc.chunk.selected = True
    for chunk in doc.chunks:
        if not params.all_chunks and not chunk.selected:
            continue
        label = chunk.label
        i = chunk_name_stats[label] = chunk_name_stats.get(label, 0)
        while True:
            name = folder + label + ("" if i==0 else "_" + str(i)) + "/"
            i += 1
            if name not in chunk_names.values():
                chunk_names[chunk.key] = name
                chunk_name_stats[label] = i
                break
    doc.chunk.selected = initial_chunk_selected

    if not params.all_frames and len(chunk_names) == 1:
        return {chunk_key: folder for chunk_key in chunk_names}

    existed = [name for name in chunk_names.values() if os.path.exists(name)]
    if len(existed) > 0:
        ok = Metashape.app.getBool('These folders will be deleted:\n"' + '"\n"'.join(existed) + '"\nAre you sure you want to continue?')
        if not ok:
            return {}
    for name in existed:
        shutil.rmtree(name)
    return chunk_names

# ========================= 标定与坐标 =========================
def compute_undistorted_calib(sensor, zero_cxy):
    border = 0
    if sensor.type != Metashape.Sensor.Type.Frame:
        return Metashape.Calibration()
    calib_initial = sensor.calibration
    w, h = calib_initial.width, calib_initial.height

    calib = Metashape.Calibration()
    calib.f, calib.width, calib.height = calib_initial.f, w, h

    left, right, top, bottom = -float("inf"), float("inf"), -float("inf"), float("inf")
    for i in range(h):
        pt = calib.project(calib_initial.unproject(Metashape.Vector([0.5, i + 0.5]))); left  = max(left, pt.x)
        pt = calib.project(calib_initial.unproject(Metashape.Vector([w-0.5, i + 0.5]))); right = min(right, pt.x)
    for i in range(w):
        pt = calib.project(calib_initial.unproject(Metashape.Vector([i + 0.5, 0.5])));   top   = max(top, pt.y)
        pt = calib.project(calib_initial.unproject(Metashape.Vector([i + 0.5, h - 0.5]))); bottom= min(bottom, pt.y)

    left   = math.ceil(left)   + border
    right  = math.floor(right) - border
    top    = math.ceil(top)    + border
    bottom = math.floor(bottom) - border

    if zero_cxy:
        new_w = min(2 * right - w, w - 2 * left)
        new_h = min(2 * bottom - h, h - 2 * top)
        new_w -= (new_w + w) % 2
        new_h -= (new_h + h) % 2
        left = (w - new_w)//2; right = (w + new_w)//2
        top  = (h - new_h)//2; bottom= (h + new_h)//2

    calib.width  = max(0, right - left)
    calib.height = max(0, bottom - top)
    calib.cx = -0.5 * (right + left - w)
    calib.cy = -0.5 * (top + bottom - h)
    return calib

def get_coord_transform(frame, use_localframe):
    if not use_localframe:
        return frame.transform.matrix
    if not frame.region:
        print("Null region, using world crs instead of local")
        return frame.transform.matrix
    fr_to_gc  = frame.transform.matrix
    gc_to_loc = frame.crs.localframe(fr_to_gc.mulp(frame.region.center))
    fr_to_loc = gc_to_loc * fr_to_gc
    return (Metashape.Matrix.Translation(-fr_to_loc.mulp(frame.region.center)) * fr_to_loc)

def compute_undistorted_calibs(frame, zero_cxy):
    print("Calibrations:")
    calibs = {}
    for sensor in frame.sensors:
        calib = compute_undistorted_calib(sensor, zero_cxy)
        if calib.width == 0 or calib.height == 0:
            continue
        calibs[sensor.key] = (sensor, calib)
        print(sensor.key, calib.f, calib.width, calib.height, calib.cx, calib.cy)
    return calibs

def get_calibs(camera, calibs):
    s_key = camera.sensor.key
    if s_key not in calibs:
        cause = "unsupported" if camera.sensor.type != Metashape.Sensor.Type.Frame else "cropped"
        print("Camera " + camera.label + " (key = " + str(camera.key) + ") has " + cause + " sensor (key = " + str(s_key) + ")")
        return (None, None)
    return (calibs[s_key][0].calibration, calibs[s_key][1])

# ========================= 轨迹/投影收集 =========================
def get_filtered_track_structure(frame, folder, calibs):
    tie_points = frame.tie_points
    cnt_cropped = 0
    tracks = {}  # { track_id: [ point indices, good projections, bad projections ] }
    images = {}  # { camera_key: [ camera, good projections, bad projections ] }
    for cam in frame.cameras:
        if cam.transform is None or cam.sensor is None or not cam.enabled:
            continue
        (calib0, calib1) = get_calibs(cam, calibs)
        if calib0 is None:
            continue

        camera_entry = [cam, [], []]
        projections = tie_points.projections[cam]
        for (i, proj) in enumerate(projections):
            track_id = proj.track_id
            if track_id not in tracks:
                tracks[track_id] = [[], [], []]
            pt = calib1.project(calib0.unproject(proj.coord))
            good = (0 <= pt.x < calib1.width and 0 <= pt.y < calib1.height)
            place = (1 if good else 2)
            if not good: cnt_cropped += 1
            pos = len(camera_entry[place])
            camera_entry[place].append((pt, proj.size, track_id))
            tracks[track_id][place].append((cam.key, pos))
        images[cam.key] = camera_entry

    for (i, pt) in enumerate(tie_points.points):
        track_id = pt.track_id
        if track_id not in tracks:
            tracks[track_id] = [[], [], []]
        tracks[track_id][0].append(i)

    print("Found", cnt_cropped, "cropped projections")
    return (tracks, images)

# ========================= 掩膜导出（高性能二值化） =========================
_TRANSLATE_TABLE = bytes.maketrans(bytes(range(256)), bytes([0 if i < 128 else 255 for i in range(256)]))

def _get_camera_mask_image(cam):
    try:
        mask_obj = cam.mask
        if mask_obj:
            return mask_obj.image()  # 单通道
    except Exception as e:
        print("Mask fetch error for camera:", cam.label, e)
    return None

def _save_gray_u8(path, data_bytes, w, h):
    img = Metashape.Image.fromstring(data_bytes, w, h, ' ', 'U8')  # 单通道灰度
    img.save(path)

# ========================= 图像/掩膜 导出 =========================
def get_output_image_name(cam):
    # 实际导出的文件名：强制 .jpg
    return swap_ext(get_camera_name(cam), ".jpg")

def get_colmap_image_name(cam, colmap_ext):
    # COLMAP 里记录的文件名：扩展名来自 UI（jpg/png），不影响磁盘上实际导出的 JPG
    return swap_ext(get_camera_name(cam), colmap_ext)

def save_undistorted_images(params, frame, folder, calibs):
    out_dir = folder + "images/"
    T = Metashape.Matrix.Diag([1, 1, 1, 1])

    # 始终使用 JPG
    c = Metashape.ImageCompression()
    c.jpeg_quality = params.jpeg_quality if params.jpeg_quality is not None else 90

    cnt = 0
    for cam in frame.cameras:
        if cam.transform is None or cam.sensor is None or not cam.enabled:
            continue
        if cam.sensor.key not in calibs:
            continue
        (calib0, calib1) = get_calibs(cam, calibs)
        if calib0 is None:
            continue

        img = cam.image().warp(calib0, T, calib1, T)
        out_name = get_output_image_name(cam)  # 强制 .jpg
        p = out_dir + out_name
        img.save(p, c)  # 明确以 JPEG 质量保存
        cnt += 1
    print("Undistorted images (JPG):", cnt)

def save_undistorted_masks(params, frame, folder, calibs):
    if not params.export_masks:
        print("Skip masks export")
        return
    out_dir = folder + "masks/"
    T = Metashape.Matrix.Diag([1, 1, 1, 1])

    cnt = 0
    for cam in frame.cameras:
        if cam.transform is None or cam.sensor is None or not cam.enabled:
            continue
        if cam.sensor.key not in calibs:
            continue
        (calib0, calib1) = get_calibs(cam, calibs)
        if calib0 is None:
            continue

        # 掩膜文件名必须与 images/ 同名（含扩展名），因此使用 get_output_image_name(cam)
        name_for_both = get_output_image_name(cam)

        mask_img = _get_camera_mask_image(cam)
        if mask_img is not None and mask_img.width > 0 and mask_img.height > 0:
            try:
                m_und = mask_img.warp(calib0, T, calib1, T)   # 对 mask 做同样未畸变
                w, h = m_und.width, m_und.height
                mb = m_und.tostring()                         # bytes, 长度 = w*h
                mb_bin = mb.translate(_TRANSLATE_TABLE)       # 二值化 <128→0, ≥128→255
                _save_gray_u8(out_dir + name_for_both, mb_bin, w, h)  # 保存为与图像同名（JPG）
                cnt += 1
                continue
            except Exception as e:
                print("Mask warp failed on", cam.label, "->", e)

        # 无 mask：导出全白灰度图，保证一一对应
        # 注意：这里也写为 JPG 名字，与 images/ 严格匹配
        w, h = calibs[cam.sensor.key][1].width, calibs[cam.sensor.key][1].height
        mb_white = bytes([255]) * (w * h)
        _save_gray_u8(out_dir + name_for_both, mb_white, w, h)
        cnt += 1

    print("Undistorted masks (binary, JPG names):", cnt, "(names match images)")

# ========================= COLMAP 写出 =========================
def save_cameras(params, folder, calibs):
    with open(folder + "sparse/0/cameras.bin", "wb") as fout:
        fout.write(u64(len(calibs)))
        for (s_key, (sensor, calib)) in calibs.items():
            fout.write(u32(s_key))
            fout.write(u32(1 if params.use_pinhole_model else 0))
            fout.write(u64(calib.width));  fout.write(u64(calib.height))
            fout.write(d64(calib.f));      # fx
            if params.use_pinhole_model:   # fy
                fout.write(d64(calib.f))
            fout.write(d64(calib.cx + calib.width * 0.5))
            fout.write(d64(calib.cy + calib.height * 0.5))
    print("Saved", len(calibs), "calibrations")

def save_images(params, frame, folder, calibs, tracks, images):
    only_good = params.only_good
    T_shift = get_coord_transform(frame, params.use_localframe)
    with open(folder + "sparse/0/images.bin", "wb") as fout:
        fout.write(u64(len(images)))
        for (cam_key, [camera, good_prjs, bad_prjs]) in images.items():
            transform = T_shift * camera.transform
            R = transform.rotation().inv()
            T = -1 * (R * transform.translation())
            Q = matrix_to_quat(R)
            fout.write(u32(cam_key))
            fout.write(d64(Q.w)); fout.write(d64(Q.x)); fout.write(d64(Q.y)); fout.write(d64(Q.z))
            fout.write(d64(T.x)); fout.write(d64(T.y)); fout.write(d64(T.z))
            fout.write(u32(camera.sensor.key))

            # 这里按 UI 指定的扩展名写入 COLMAP 中的图片名（不影响磁盘上的 JPG）
            colmap_name = get_colmap_image_name(camera, params.colmap_image_ext)
            fout.write(bstr(colmap_name))

            prjs = (good_prjs if only_good else good_prjs + bad_prjs)
            fout.write(u64(len(prjs)))
            for (pt, size, track_id) in prjs:
                track_id = (track_id if len(tracks[track_id][0]) == 1 else -1)
                fout.write(d64(pt.x)); fout.write(d64(pt.y)); fout.write(u64(track_id))
    print("Saved", len(images), "cameras (image names ext in COLMAP:", params.colmap_image_ext, ")")

def save_points(params, frame, folder, calibs, tracks, images):
    only_good = params.only_good
    T = get_coord_transform(frame, params.use_localframe)
    num_pts = sum(1 for (tid, v) in tracks.items() if len(v[0]) == 1)
    with open(folder + "sparse/0/points3D.bin", "wb") as fout:
        fout.write(u64(num_pts))
        for (track_id, [points, good_prjs, bad_prjs]) in tracks.items():
            if len(points) != 1: continue
            point = frame.tie_points.points[points[0]]
            pt = T * point.coord
            track = frame.tie_points.tracks[track_id]
            fout.write(u64(track_id))
            fout.write(d64(pt.x)); fout.write(d64(pt.y)); fout.write(d64(pt.z))
            fout.write(u8(track.color[0])); fout.write(u8(track.color[1])); fout.write(u8(track.color[2]))
            fout.write(d64(0))
            num = (len(good_prjs) if only_good else len(good_prjs) + len(bad_prjs))
            fout.write(u64(num))
            for (camera_key, proj_idx) in good_prjs:
                fout.write(u32(camera_key)); fout.write(u32(proj_idx))
            if not only_good:
                # 正确写入 bad 投影：索引 = bad 的原索引 + good 数量偏移
                for (camera_key, proj_idx) in bad_prjs:
                    fout.write(u32(camera_key)); fout.write(u32(proj_idx + len(images[camera_key][1])))
    print("Saved", num_pts, "points from", len(tracks), "tracks")

# ========================= 参数/GUI/主流程 =========================
class ExportSceneParams():
    def __init__(self):
        self.all_chunks = False
        self.all_frames = False
        self.zero_cxy = True
        self.use_localframe = True
        self.jpeg_quality = 90          # 仅对 JPG 生效
        self.export_images = True
        self.export_masks = True        # 导出并行 masks/
        self.confirm_deletion = True
        self.use_pinhole_model = True
        self.only_good = True
        # 新增：COLMAP 中记录的图片扩展名（仅写入元数据，磁盘实际图片始终 .jpg）
        self.colmap_image_ext = ".jpg"  # 可设为 ".jpg" 或 ".png"

    def log(self):
        print("All chunks:", self.all_chunks)
        print("All frames:", self.all_frames)
        print("Zero cx and cy:", self.zero_cxy)
        print("Use localframe:", self.use_localframe)
        print("JPEG quality:", self.jpeg_quality)
        print("Export images:", self.export_images)
        print("Export masks:", self.export_masks)
        print("Confirm deletion:", self.confirm_deletion)
        print("Use pinhole model:", self.use_pinhole_model)
        print("Only uncropped projections:", self.only_good)
        print("COLMAP image name extension:", self.colmap_image_ext)

def export_for_gaussian_splatting(params = ExportSceneParams(), progress = QtWidgets.QProgressBar()):
    log_result = lambda x: print("", x, "-----------------------------------", sep="\n")
    progress.setMinimum(0); progress.setMaximum(1000)
    set_progress = lambda x: progress.setValue(int(x * 1000))
    params.log()

    folder = Metashape.app.getExistingDirectory("Output folder")
    if len(folder) == 0:
        log_result("No chosen folder"); return
    folder = folder + "/"; print(folder)

    chunk_dirs = get_chunk_dirs(folder, params)
    if len(chunk_dirs) == 0:
        log_result("Aborted"); return

    chunk_num = len(chunk_dirs)
    for chunk_id, (chunk_key, chunk_folder) in enumerate(chunk_dirs.items()):
        chunk = [ck for ck in Metashape.app.document.chunks if ck.key == chunk_key]
        if len(chunk) != 1:
            print("Chunk not found, key =", chunk_key); continue
        chunk = chunk[0]

        frame_num = len(chunk.frames) if params.all_frames else 1
        prog_step = 1 / chunk_num
        set_progress(prog_step * chunk_id)
        set_progress_frame = lambda n: set_progress(prog_step * (chunk_id + n / frame_num))
        frame_cnt = 0

        for frame_id, frame in enumerate(chunk.frames):
            if not frame.tie_points: continue
            if not params.all_frames and not (frame == chunk.frame): continue
            set_progress_frame(frame_cnt); frame_cnt += 1

            out_folder = chunk_folder + ("" if frame_num == 1 else "frame_" + str(frame_id).zfill(6) + "/")
            print("\n" + out_folder)

            if not build_dir_structure(out_folder, params.confirm_deletion):
                log_result("Aborted"); return

            calibs = compute_undistorted_calibs(frame, params.zero_cxy)
            (tracks, images) = get_filtered_track_structure(frame, out_folder, calibs)

            if params.export_images:
                save_undistorted_images(params, frame, out_folder, calibs)
            if params.export_masks:
                save_undistorted_masks(params, frame, out_folder, calibs)
            save_cameras(params, out_folder, calibs)
            save_images(params, frame, out_folder, calibs, tracks, images)
            save_points(params, frame, out_folder, calibs, tracks, images)

    set_progress(1); log_result("Done")

class CollapsibleGroupBox(QtWidgets.QGroupBox):
    def __init__(self, parent=None):
        QtWidgets.QGroupBox.__init__(self, parent)
        self.toggled.connect(self.onCheckedChanged)
        self.maxHeight = self.maximumHeight()
    def onCheckedChanged(self, is_on):
        if not is_on: self.oldSize = self.size()
        for child in self.children():
            if isinstance(child, QtWidgets.QWidget):
                child.setVisible(is_on)
        if is_on:
            self.setMaximumHeight(self.maxHeight); self.resize(self.oldSize)
        else:
            self.maxHeight = self.maximumHeight()
            self.setMaximumHeight(QtGui.QFontMetrics(self.font()).height() + 4)

class ExportSceneGUI(QtWidgets.QDialog):
    def run_export(self):
        for b in self.buttons: b.setEnabled(False)
        params = ExportSceneParams()
        params.all_chunks     = self.radioBtn_allC.isChecked()
        params.all_frames     = self.radioBtn_allF.isChecked()
        params.zero_cxy       = self.zcxyBox.isChecked()
        params.use_localframe = self.locFrameBox.isChecked()
        params.jpeg_quality   = self.imgQualSpBox.value()
        params.export_images  = self.expImagesBox.isChecked()
        params.export_masks   = self.expMasksBox.isChecked()
        # 新增：从下拉框获取 COLMAP 文件名扩展名
        params.colmap_image_ext = "." + self.colmapExtCombo.currentText().lower()
        try:
            export_for_gaussian_splatting(params, self.pBar)
        finally:
            self.done(0)

    def __init__(self, parent):
        QtWidgets.QDialog.__init__(self, parent)
        self.setWindowTitle("Export scene in Colmap format:")

        defaults = ExportSceneParams()

        self.btnQuit = QtWidgets.QPushButton("Quit");   self.btnQuit.setFixedSize(100,25)
        self.btnP1   = QtWidgets.QPushButton("Export"); self.btnP1.setFixedSize(100,25)
        self.pBar = QtWidgets.QProgressBar(); self.pBar.setTextVisible(False); self.pBar.setFixedSize(100,25)

        self.chnkTxt = QtWidgets.QLabel("Chunks:"); self.chnkTxt.setFixedSize(100,25)
        self.frmsTxt = QtWidgets.QLabel("Frames:"); self.frmsTxt.setFixedSize(100,25)

        self.chunk_group = QtWidgets.QButtonGroup()
        self.radioBtn_allC = QtWidgets.QRadioButton("all chunks")
        self.radioBtn_selC = QtWidgets.QRadioButton("selected")
        self.chunk_group.addButton(self.radioBtn_selC); self.chunk_group.addButton(self.radioBtn_allC)
        self.radioBtn_allC.setChecked(defaults.all_chunks); self.radioBtn_selC.setChecked(not defaults.all_chunks)

        self.frames_group = QtWidgets.QButtonGroup()
        self.radioBtn_allF = QtWidgets.QRadioButton("all frames")
        self.radioBtn_selF = QtWidgets.QRadioButton("active")
        self.frames_group.addButton(self.radioBtn_selF); self.frames_group.addButton(self.radioBtn_allF)
        self.radioBtn_allF.setChecked(defaults.all_frames); self.radioBtn_selF.setChecked(not defaults.all_frames)

        self.zcxyTxt = QtWidgets.QLabel("Enforce zero cx, cy"); self.zcxyTxt.setFixedSize(140,25)
        self.zcxyBox = QtWidgets.QCheckBox(); self.zcxyBox.setChecked(defaults.zero_cxy)

        self.locFrameTxt = QtWidgets.QLabel("Use localframe"); self.locFrameTxt.setFixedSize(140,25)
        self.locFrameBox = QtWidgets.QCheckBox(); self.locFrameBox.setChecked(defaults.use_localframe)

        self.imgQualTxt = QtWidgets.QLabel("JPEG quality"); self.imgQualTxt.setFixedSize(140,25)
        self.imgQualSpBox = QtWidgets.QSpinBox(); self.imgQualSpBox.setMinimum(0); self.imgQualSpBox.setMaximum(100); self.imgQualSpBox.setValue(defaults.jpeg_quality)

        self.expImagesTxt = QtWidgets.QLabel("Export images"); self.expImagesTxt.setFixedSize(140,25)
        self.expImagesBox = QtWidgets.QCheckBox(); self.expImagesBox.setChecked(defaults.export_images)

        self.expMasksTxt = QtWidgets.QLabel("Export masks"); self.expMasksTxt.setFixedSize(140,25)
        self.expMasksBox = QtWidgets.QCheckBox(); self.expMasksBox.setChecked(defaults.export_masks)

        # ===== 新增：COLMAP 文件名扩展名选项（仅影响 images.bin 里记录的文件扩展名） =====
        self.colmapExtTxt = QtWidgets.QLabel("COLMAP image name ext"); self.colmapExtTxt.setFixedSize(180,25)
        self.colmapExtCombo = QtWidgets.QComboBox(); self.colmapExtCombo.setFixedWidth(120)
        self.colmapExtCombo.addItems(["jpg", "png"])
        self.colmapExtCombo.setCurrentText("jpg")
        self.colmapExtCombo.setToolTip("Only affects the extension recorded in COLMAP images.bin.\nActual exported images on disk are ALWAYS JPG.")

        general_layout = QtWidgets.QGridLayout(); general_layout.setSpacing(9)
        general_layout.addWidget(self.chnkTxt, 1, 0); general_layout.addWidget(self.radioBtn_allC, 1, 1); general_layout.addWidget(self.radioBtn_selC, 1, 2)
        general_layout.addWidget(self.frmsTxt, 2, 0); general_layout.addWidget(self.radioBtn_allF, 2, 1); general_layout.addWidget(self.radioBtn_selF, 2, 2)
        general_layout.addWidget(self.zcxyTxt, 3, 0); general_layout.addWidget(self.zcxyBox, 3, 1)
        general_layout.addWidget(self.locFrameTxt, 4, 0); general_layout.addWidget(self.locFrameBox, 4, 1)
        general_layout.addWidget(self.imgQualTxt, 5, 0); general_layout.addWidget(self.imgQualSpBox, 5, 1, 1, 2)

        advanced_layout = QtWidgets.QGridLayout(); advanced_layout.setSpacing(9)
        advanced_layout.addWidget(self.expImagesTxt, 0, 0); advanced_layout.addWidget(self.expImagesBox, 0, 1)
        advanced_layout.addWidget(self.expMasksTxt, 1, 0);  advanced_layout.addWidget(self.expMasksBox, 1, 1)
        advanced_layout.addWidget(self.colmapExtTxt, 2, 0); advanced_layout.addWidget(self.colmapExtCombo, 2, 1)

        self.gbGeneral = QtWidgets.QGroupBox(); self.gbGeneral.setLayout(general_layout); self.gbGeneral.setTitle("General")
        self.gbAdvanced = CollapsibleGroupBox(); self.gbAdvanced.setLayout(advanced_layout); self.gbAdvanced.setTitle("Advanced")
        self.gbAdvanced.setCheckable(True); self.gbAdvanced.setChecked(False)
        self.gbAdvanced.toggled.connect(lambda: QtCore.QTimer.singleShot(20, lambda: self.adjustSize()))

        layout = QtWidgets.QGridLayout()
        layout.addWidget(self.gbGeneral, 0, 0, 1, 3)
        layout.addWidget(self.gbAdvanced, 1, 0, 1, 3)
        layout.addItem(QtWidgets.QSpacerItem(1, 1, QtWidgets.QSizePolicy.Minimum, QtWidgets.QSizePolicy.MinimumExpanding))
        layout.addWidget(self.pBar, 3, 0); layout.addWidget(self.btnP1, 3, 1); layout.addWidget(self.btnQuit, 3, 2)
        self.setLayout(layout)

        self.buttons = [self.btnP1, self.btnQuit, self.radioBtn_allC, self.radioBtn_selC, self.radioBtn_allF, self.radioBtn_selF,
                        self.zcxyBox, self.locFrameBox, self.imgQualSpBox, self.expImagesBox, self.expMasksBox, self.colmapExtCombo]

        QtCore.QObject.connect(self.btnP1, QtCore.SIGNAL("clicked()"), self.run_export)
        QtCore.QObject.connect(self.btnQuit, QtCore.SIGNAL("clicked()"), self, QtCore.SLOT("reject()"))
        self.exec()

def export_for_gaussian_splatting_gui():
    app = QtWidgets.QApplication.instance()
    parent = app.activeWindow()
    dlg = ExportSceneGUI(parent)

label = "Scripts/Export Colmap project (for Gaussian Splatting)"
Metashape.app.addMenuItem(label, export_for_gaussian_splatting_gui)
print("To execute this script press {}".format(label))
# 可直接：export_for_gaussian_splatting()
