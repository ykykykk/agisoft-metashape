import Metashape
import numpy as np

# 获取当前项目的活动块
chunk = Metashape.app.document.chunk

# 遍历块中的每个相机
for camera in chunk.cameras:
    # 检查相机是否启用并且有关联的遮罩
    if camera.enabled and camera.mask:
        print(f"Processing {camera.label}...")
        
        # 获取相机的图像
        image = camera.image()
        image_size = (image.height, image.width)
        
        # 创建一个与图像相同大小的全黑遮罩
        black_mask = np.zeros(image_size, dtype=np.uint8)
        
        # 从相机遮罩获取遮罩图像
        mask_image = camera.mask.image()
        
        # 遍历遮罩图像的每个像素
        for y in range(mask_image.height):
            for x in range(mask_image.width):
                # 如果遮罩像素是黑色的，将原图像对应的像素设置为黑色
                if mask_image.read_pixel(x, y)[0] == 0:
                    black_mask[y, x] = 0
                else:
                    # 获取并设置原图像的像素值
                    pixel = image.read_pixel(x, y)
                    black_mask[y, x] = pixel[0]  # 假设是灰度图像

        # 将修改后的图像保存到一个新文件
        output_path = f"masked_{camera.label}.jpg"
        Metashape.Image.fromarray(black_mask).save(output_path)
        print(f"Saved masked image to {output_path}")
