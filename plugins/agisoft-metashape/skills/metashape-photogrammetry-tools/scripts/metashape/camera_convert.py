import Metashape

# 检查Metashape版本的兼容性
compatible_major_version = "2.1"
found_major_version = ".".join(Metashape.app.version.split('.')[:2])
if found_major_version != compatible_major_version:
    raise Exception("Incompatible Metashape version: {} != {}".format(found_major_version, compatible_major_version))

def update_camera_calibration_with_variant_params():
    print("Script started...")

    # 获取当前激活的chunk
    chunk = Metashape.app.document.chunk

    # 遍历chunk中的所有相机
    for camera in chunk.cameras:
        if not camera.type == Metashape.Camera.Type.Regular:  # 跳过非常规类型的相机
            continue

        # 检查是否存在变体参数
        variant_params = camera.photo.meta.get('Exif/VariantParameters')
        if not variant_params:
            print(f"No variant parameters found for camera {camera.label}. Skipping...")
            continue
        
        # 创建或复用传感器对象，用于设置变体参数
        sensor = camera.sensor
        new_calibration = sensor.calibration.copy()  # 复制当前校准对象，以便修改

        # 举例：我们将变体参数写入校准的焦距中，具体键名根据实际情况调整
        if 'FocalLength' in variant_params:
            new_calibration.focal_length = float(variant_params['FocalLength'])
        
        # 更新相机的传感器校准
        sensor.calibration = new_calibration
        print(f"Updated calibration for camera {camera.label} with variant parameters.")

    print("Script finished.")

# 注册脚本到Metashape的菜单中
label = "Scripts/Update Camera Calibration with Variant Params"
Metashape.app.addMenuItem(label, update_camera_calibration_with_variant_params)
print(f"To execute this script, select {label} from the Scripts menu.")
