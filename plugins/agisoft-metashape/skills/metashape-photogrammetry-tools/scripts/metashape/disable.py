import Metashape

def disable_photos_not_in_list(txt_file_path):
    # 读取 txt 文件中的照片列表
    with open(txt_file_path, 'r') as f:
        listed_photos = f.read().splitlines()

    # 获取当前激活的 chunk
    doc = Metashape.app.document
    if len(doc.chunks) == 0:
        print('当前项目中没有 chunk。')
        return
    chunk = doc.chunk

    # 遍历 chunk 中的所有照片，如果照片不在 txt 文件的列表中，则禁用它
    for camera in chunk.cameras:
        if os.path.basename(camera.photo.path) not in listed_photos:
            camera.enabled = False

    print("未列出的照片已被禁用。")

# 指定 txt 文件路径
txt_file_path = 'C:\\Users\\yk\\Desktop\\file_list.txt'  # 修改为你的 txt 文件实际路径

# 执行脚本
disable_photos_not_in_list(txt_file_path)