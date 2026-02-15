from Cn2n import cn2n, isallupnum
from natsort import ns, natsorted
import re,time,os,traceback
from threading import Thread
from  random import randint
from  win32api import GetSystemMetrics,MessageBox
from win32con import SM_CXSCREEN,SM_CYSCREEN,MB_YESNO,MB_ICONASTERISK
from multiprocessing import Pool,cpu_count,Queue
from functools import partial

def center_window(window, width, height):
    """将窗口置于屏幕中央"""
    screen_width = GetSystemMetrics(SM_CXSCREEN)
    screen_height = GetSystemMetrics(SM_CYSCREEN)
    x = (screen_width - width) // 2
    y = (screen_height - height) // 2
    window.geometry(f"{width}x{height}+{x}+{y}")


def thread_it(func, *args):
    """在独立线程中运行函数，避免阻塞GUI"""
    t = Thread(target=func, args=args)
    t.daemon = True
    t.start()


def is_color_image(image):
    """
    判断图片是否为彩色（简单抽样检测）
    标准：RGB模式下随机采样点，若任一通道差>=15则视为彩色
    """
    try:
        rgb_image = image.convert('RGB')
    except:
        return False
    width, height = image.size
    # 划分网格，采样5个区域
    grid_w = max(1, width // 200)
    grid_h = max(1, height // 200)
    for _ in range(5):
        # 随机选择一个网格区域（避开边缘）
        gx = randint(30, 70)
        gy = randint(30, 70)
        start_x = (gx - 1) * grid_w
        start_y = (gy - 1) * grid_h
        for x in range(start_x, start_x + 5):
            for y in range(start_y, start_y + 5):
                if x >= width or y >= height:
                    continue
                r, g, b = rgb_image.getpixel((x, y))
                if max(r, g, b) - min(r, g, b) >= 15:
                    return True
    return False


def natural_sort(file_list):
    """自然排序，与Windows资源管理器排序一致"""
    return natsorted(file_list, alg=ns.PATH)


def get_dir_name(path):
    """从路径中提取最末尾的文件夹名"""
    path = path.replace('\\', '/')
    return path.rstrip('/').split('/')[-1]


def is_image_file(file_path):
    """判断文件是否为图片（基于MIME类型）"""
    try:
        from filetype import guess
        kind = guess(file_path)
        return kind is not None and 'image' in kind.mime
    except:
        return False


def extract_number_from_right(s):
    """
    从字符串右侧提取连续数字，返回 (前缀, 数字)
    若没有数字则返回 False
    """
    for i in range(len(s)):
        char = s[-1 - i]
        if not ('0' <= char <= '9') or isallupnum(char):  # 排除上标数字等
            if i > 0:
                return s[:-i], int(s[-i:])
            break
    return False


def parse_series_name(name):
    """
    解析系列名称，尝试识别常见的系列格式：
    - 第X卷/章 (X可为数字、中文数字、罗马数字)
    - Vol.X
    - 上/中/下 卷/章
    - 以数字结尾
    返回 (系列名, 序号) 或 False
    """
    # 模式1: 第X卷/章
    m = re.search(r'(第(\d+|[一二三四五六七八九十ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]+)[卷巻章])', name)
    if m:
        series = name[:m.start()]
        num_str = m.group(2)
        return series, cn2n(num_str)

    # 模式2: Vol.X
    m = re.search(r'Vol\.(\d+)', name, re.IGNORECASE)
    if m:
        series = name[:m.start()]
        return series, int(m.group(1))

    # 模式3: 上/中/下卷
    m = re.search(r'([上中下])[卷巻章]', name)
    if m:
        series = name[:m.start()]
        num_map = {'上': 1, '中': 2, '下': 3}
        return series, num_map[m.group(1)]

    # 模式4: 结尾的上/中/下
    m = re.search(r'([上中下])\s*$', name)
    if m:
        series = name[:m.start()].strip()
        num_map = {'上': 1, '中': 2, '下': 3}
        return series, num_map[m.group(1)]

    # 模式5: 结尾数字
    return extract_number_from_right(name)


def find_series_in_folders(folder_list):
    """
    从文件夹列表中检测系列，返回字典 {系列名: [文件夹路径列表]}
    并从原列表中移除属于系列的单个项
    """
    series_dict = {}
    remaining = []
    # 先按名称分组，处理相同名称的（可能是多路径同名）
    name_to_paths = {}
    for path, name in folder_list:
        name_to_paths.setdefault(name, []).append(path)

    # 处理同名情况（例如两个不同目录都叫“第一章”）
    for name, paths in name_to_paths.items():
        if len(paths) > 1:
            # 同名合并为一个系列，按路径排序
            series_dict[name] = sorted(paths)
        else:
            remaining.append([paths[0], name])

    # 再处理系列命名模式
    folder_list[:] = remaining  # 更新为剩余未处理项
    i = 0
    while i < len(folder_list):
        path, name = folder_list[i]
        parsed = parse_series_name(name)
        if not parsed:
            i += 1
            continue
        series_name, seq = parsed
        # 收集同系列的所有项
        series_items = [(path, name, seq)]
        jlist=[]            # 可能要从folderlist中删除的内容
        j = i + 1
        while j < len(folder_list):
            p2, n2 = folder_list[j]
            p2_parsed = parse_series_name(n2)
            if p2_parsed and p2_parsed[0].replace(' ', '') == series_name.replace(' ', ''):
                series_items.append((p2, n2, p2_parsed[1]))
                jlist.append(j)
            j += 1
        if len(series_items) > 1:
            # 按序号排序
            series_items.sort(key=lambda x: x[2])
            # 如果系列中的seq并不是连续的，说明有缺失，则不视为系列
            num_seq=[si[2] for si in series_items]
            num_seqd1=[num-1 for num in num_seq]
            if num_seq[0]==1 and  num_seqd1[1:]==num_seq[:-1]:
                # 将路径添加到最终系列名单中
                series_dict[series_name] = [item[0] for item in series_items]
                # jlist中的已经添加到系列名单，因此在folder_list中删除，不再统计
                folder_list=[folder for ifolder,folder in enumerate(folder_list) if ifolder not in jlist]
                folder_list.pop(i)  # 移除当前项，因此 i不用+=1
                continue
            else:
                i+=1
        else:
            i += 1
    return series_dict,folder_list


def simple_multiProcess(func,var_para,fix_para=[],process_num=1):
    """
    简单调用多进程，可变参数会放在固定参数之后传入
    func最后的返回值被收集到一起返回，因此这个方法在收集结果上会比较慢
    目前只能用这个是因为，multiprocessing 的一些共享变量无法传递复数，所以不方便做计算用
    【注意】固定参数会被复制多分给多核进行隔离运算，内存占用奇大无比
    @param func:
    @param var_para: 可变参数
    @param fix_para: 固定参数
    @param process_num:
    @return:
    """
    pnum=process_num if process_num<cpu_count() else cpu_count()
    pool = Pool(pnum)
    pf = partial(func,*fix_para)
    rets = pool.map(pf,var_para)  # 最后数组里面的即是可变参数x数组
    return rets

def get_image_files(folder):
    """获取文件夹内所有图片文件，并自然排序"""
    files = os.listdir(folder)
    images = [f for f in files if is_image_file(os.path.join(folder, f))]
    return natural_sort(images)