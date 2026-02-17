from tkinter import Tk,Frame,Label,Spinbox,Checkbutton,Button,Entry,Canvas,Text,\
    DISABLED,IntVar,StringVar,END,NORMAL
from common import *
import fitz
from PIL import Image
import configparser
import re,time,os,traceback
from queue import Empty as qEmpty

# ------------------------------ 多进程相关 ------------------------------
def deal_image_multi(imp,inqueue:Queue,outqueue:Queue,stop_flag:pValue,hang_flag:pValue,folder,tempfs,color_img_quality,min_ram_size):
    '''
    子进程任务总线
    :param inqueue:             multiprocessing.Queue   输入队列
    :param outqueue:                                    输出队列，在总进程轮询
    :param stop_flag:            multiprocessing.Value  控制是否终止
    :param hang_flag:                                   控制暂停
    :param folder:
    :param color_img_quality:
    :param min_ram_size:
    :return:
    '''
    while stop_flag.value==0:
        while hang_flag.value==1:
            time.sleep(1)
        try:
            img_name = inqueue.get_nowait()
        except qEmpty:
            return
        res=_compress_image_multi(folder,tempfs, img_name, color_img_quality, min_ram_size,outqueue,imp)
        outqueue.put(res)

def _compress_image_multi(folder,tempfs, img_name,color_img_quality,min_ram_size,outqueue,imp):
    """
    压缩单张图片，返回 (临时文件路径, 原大小, 新大小)
    如果失败，新大小为 None
    """
    img_path = os.path.join(folder, img_name)
    img = Image.open(img_path)
    old_size = os.path.getsize(img_path)
    temp_path = os.path.join(tempfs, img_name[:img_name.rfind('.')] + '_resize.jpg')
    iscolor=is_color_image(img)
    # 判断是否为彩色
    if iscolor:
        quality = color_img_quality
        new_size = _resave_image_multi(img, temp_path, quality,outqueue)
    else:
        # 灰度图：尝试逐步降低质量直到满足大小
        quality = 90
        step = 5

        new_size = old_size
        while new_size > min_ram_size and quality > 30:
            new_size = _resave_image_multi(img, temp_path, quality,outqueue)
            if new_size is None:
                break
            quality -= step
        # 如果从未压缩过，至少压缩一次以确保格式统一
        if quality == 90:
            new_size = _resave_image_multi(img, temp_path, 90,outqueue)

    img.close()
    return img_name, old_size, new_size,iscolor,imp

def _resave_image_multi(img, save_path, quality,outqueue):
    """以指定质量保存图片为 JPEG，返回文件大小；失败返回 None"""
    try:
        if img.mode != 'RGB':
            img = img.convert('RGB')
        img.save(save_path, quality=quality, format='JPEG')
        return os.path.getsize(save_path)
    except:
        outqueue.put(traceback.format_exc() + '\n')
        return None


# ------------------------------ 配置管理 ------------------------------
class Config:
    """管理应用程序配置，从 config.ini 读取或写入"""
    DEFAULT_MIN_PIC_NUM = 5
    DEFAULT_SAVE_PATH = 'pdf'
    DEFAULT_MIN_RAM_SIZE = 512 * 1024
    DEFAULT_COLOR_IMG_QUALITY = 90
    DEFAULT_RE_PATTERN = r'\[.+\]\s*\S+'
    DEFAULT_SHOW_SETTINGS = 'Y'
    CONFIG_FILE = "config.ini"
    DEFAULT_MULTI_NUM = 1

    def __init__(self):
        self.min_pic_num = self.DEFAULT_MIN_PIC_NUM
        self.save_path = self.DEFAULT_SAVE_PATH
        self.min_ram_size = self.DEFAULT_MIN_RAM_SIZE
        self.color_img_quality = self.DEFAULT_COLOR_IMG_QUALITY
        self.re_pattern = self.DEFAULT_RE_PATTERN
        self.show_settings = self.DEFAULT_SHOW_SETTINGS
        self.multi_num = self.DEFAULT_MULTI_NUM
        self.load()

    def load(self):
        """从配置文件加载设置，若文件不存在则创建默认配置"""
        if not os.path.exists(self.CONFIG_FILE):
            self._write_default_config()
        else:
            cf = configparser.ConfigParser()
            cf.read(self.CONFIG_FILE,encoding='utf-8')
            try:
                self.min_pic_num = int(cf.get("settings", "minpicnum"))
                self.save_path = cf.get("settings", "savepath")
                self.min_ram_size = int(cf.get("settings", "minramsize"))
                self.color_img_quality = int(cf.get("settings", "colorimgquality"))
                self.re_pattern = cf.get("settings", "re")
                self.show_settings = cf.get("settings", "showsettings", fallback='Y')
                self.multi_num = int(cf.get("settings", "multinum"))
            except (configparser.NoSectionError, configparser.NoOptionError, ValueError):
                # 若配置损坏，重新生成
                self._write_default_config()

    def save(self):
        """将当前设置写入配置文件"""
        cf = configparser.ConfigParser()
        cf["settings"] = {
            'minpicnum': str(self.min_pic_num),
            'savepath': self.save_path,
            'minramsize': str(self.min_ram_size),
            'colorimgquality': str(self.color_img_quality),
            're': self.re_pattern,
            'showsettings': self.show_settings,
            "multinum":str(self.multi_num)
        }
        with open(self.CONFIG_FILE, 'w',encoding='utf-8') as f:
            cf.write(f)
            self._write_config_comments(f)

    def _write_default_config(self):
        """写入默认配置文件"""
        cf = configparser.ConfigParser()
        cf["settings"] = {
            'minpicnum': str(self.DEFAULT_MIN_PIC_NUM),
            'savepath': self.DEFAULT_SAVE_PATH,
            'minramsize': str(self.DEFAULT_MIN_RAM_SIZE),
            'colorimgquality': str(self.DEFAULT_COLOR_IMG_QUALITY),
            're': self.DEFAULT_RE_PATTERN,
            'showsettings': self.DEFAULT_SHOW_SETTINGS,
            "multinum": str(self.DEFAULT_MULTI_NUM)
        }
        with open(self.CONFIG_FILE, 'w',encoding='utf-8') as f:
            cf.write(f)
            self._write_config_comments(f)

    def _write_config_comments(self, f):
        """向配置文件追加说明注释"""
        comments = """
# 本文件为配置文件
# minpicnum：文件夹内图片的最少数目
# savepath：PDF保存路径
# minramsize：单图片压缩到的最小体积，单位字节
# colorimgquality：彩色图片的最低压缩质量(上限99，10大约压缩到原来的1/5)
# re：自动匹配文件夹名称的正则，若符合则选为生成的PDF名称
# showsettings：打开软件时是否显示设置界面，Y/N
# multinum: 并行运行，可选值为[1,cpu数量]
"""
        f.write(comments)

# ------------------------------ GUI 主类 ------------------------------
class ImageToPdfApp:
    def __init__(self):
        self.config = Config()
        self.root = Tk(className='图片批量转PDF')
        self.root.resizable(0, 0)
        center_window(self.root, 500, 200)
        self.tempfs='tempfiles'
        # 创建临时文件夹
        if not os.path.exists(self.tempfs):
            os.mkdir(self.tempfs)
        self._init_para()
        # 创建界面
        if self.config.show_settings == 'Y':
            self.show_settings_page()
        else:
            self.show_main_page()

        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.root.mainloop()

    def _init_para(self):
        # 界面控件变量
        self.input_entry = None
        self.confirm_button = None
        self.settings_button = None
        self.hang_button = None
        self.open_dir_button = None
        self.text_widget = None
        self.text_button = None
        self.bar1_label = None
        self.bar1_canvas = None
        self.bar1_fill = None
        self.bar1_percent_label = None
        self.bar2_label = None
        self.bar2_canvas = None
        self.bar2_fill = None
        self.bar2_percent_label = None
        self.whole_num_label = None

        # 状态变量
        self.show_text = False  # 是否显示详情文本框
        self.log_text = ''  # 累积的日志信息
        self.warning_log = ''  # 警告信息
        self.hang_flag = False  # 暂停标志
        self.hang_time = 0  # 暂停累计时间（秒）
        self.stop_flag = False  # 停止标志（窗口关闭时）
        self.current_pic = ''  # 当前处理的图片名（用于错误日志）
        self.pdf_doc = None  # 当前PDF文档对象
        self.sub_current = None  # 当前子进度
        self.sub_total = None  # 总子进度
        self.stop_flag_multi = pValue('b', 0)  # 0: 运行, 1: 停
        self.hang_flag_multi = pValue('b', 0)
        self.processes = []
        self.inqueue = None
        self.outqueue = None
        self.sub_results = []  # 临时储存子进程数据

        # 数据变量
        self.valid_folders = []  # 格式：[(路径, PDF名), ...]
        self.total_count = 0  # 总任务数
        self.current_index = 0  # 当前进度索引

    # ------------------------------ 界面构建 ------------------------------
    def show_settings_page(self):
        """显示设置页面"""
        # 清空原有内容
        for widget in self.root.winfo_children():
            widget.destroy()
        self._init_para()

        frame = Frame(self.root, height=200, width=500)
        frame.pack_propagate(0)
        frame.pack()

        Label(frame, text='设置页面', fg='red').place(x=230, y=0)

        # 最低图片数量
        Label(frame, text='最低图片数量').place(x=10, y=30)
        self.min_pic_var = IntVar(value=self.config.min_pic_num)
        Spinbox(frame, from_=0, to=1000, textvariable=self.min_pic_var, width=10).place(x=100, y=30)

        # PDF保存路径
        Label(frame, text='PDF保存地址').place(x=10, y=70)
        self.save_path_var = StringVar(value=self.config.save_path)
        Entry(frame, textvariable=self.save_path_var, width=50).place(x=100, y=70)

        # 压缩大小（KB）
        Label(frame, text='KB').place(x=380, y=30)
        Label(frame, text='图片压缩至').place(x=220, y=30)
        self.min_ram_kb = IntVar(value=self.config.min_ram_size // 1024)
        Spinbox(frame, from_=0, to=99999, textvariable=self.min_ram_kb, width=10).place(x=290, y=30)

        # 彩色图片质量
        Label(frame, text='彩色图片缩放质量(上限95)').place(x=10, y=110)
        self.color_quality_var = IntVar(value=self.config.color_img_quality)
        Spinbox(frame, from_=10, to=95, textvariable=self.color_quality_var, width=10).place(x=170, y=110)

        # 多进程数
        Label(frame, text='进程数(>1为多进程模式)').place(x=260, y=110)
        self.multi_num_var=IntVar(value=self.config.multi_num)
        Spinbox(frame, from_=1, to=cpu_count(), textvariable=self.multi_num_var, width=10).place(x=400, y=110)

        # 不再自动弹出设置界面
        self.no_auto_settings_var = IntVar(value=1 if self.config.show_settings == 'N' else 0)
        Checkbutton(frame, text='不再自动弹出设置界面', variable=self.no_auto_settings_var).place(x=10, y=150)

        # 按钮
        Button(frame, text='保存设置', command=self.save_settings).place(x=320, y=145)
        Button(frame, text='退出设置', command=self.exit_settings).place(x=420, y=145)

    def save_settings(self):
        """保存设置到配置"""
        new_path = self.save_path_var.get().strip()
        if not os.path.exists(new_path):
            MessageBox(0, "保存地址不存在", "提醒", MB_ICONASTERISK)
            return
        self.config.min_pic_num = self.min_pic_var.get()
        self.config.save_path = new_path
        self.config.min_ram_size = self.min_ram_kb.get() * 1024
        self.config.color_img_quality = self.color_quality_var.get()
        self.config.show_settings = 'N' if self.no_auto_settings_var.get() == 1 else 'Y'
        self.config.multi_num = self.multi_num_var.get()
        self.config.save()

    def exit_settings(self):
        """退出设置页面，返回主页面"""
        # 检查是否有未保存更改
        if (self.config.min_pic_num != self.min_pic_var.get() or
            self.config.save_path != self.save_path_var.get() or
            self.config.min_ram_size != self.min_ram_kb.get() * 1024 or
            self.config.color_img_quality != self.color_quality_var.get() or
            self.config.multi_num != self.multi_num_var.get() or
            ('N' if self.no_auto_settings_var.get() == 1 else 'Y') != self.config.show_settings):
            if MessageBox(0, "设置已被修改，是否保存？", "提示", MB_YESNO) == 6:
                self.save_settings()
        self.show_main_page()

    def show_main_page(self):
        """显示主操作页面"""
        for widget in self.root.winfo_children():
            widget.destroy()

        # 输入目录
        Label(self.root, text='请输入目录地址：').place(x=10, y=10)
        self.input_entry = Entry(self.root, width=45)
        self.input_entry.place(x=120, y=10)
        self.input_entry.bind('<Key-Return>', lambda e: self.start_conversion())
        self.confirm_button = Button(self.root, text='确定', command=self.start_conversion)
        self.confirm_button.place(x=450, y=5)

        self.use_series_var=IntVar(value=0)
        self.series_checkbutton=Checkbutton(self.root, text="将同一系列的书名整合制作成单一份PDF", variable=self.use_series_var, onvalue=1, offvalue=0)
        self.series_checkbutton.place(x=10,y=30)


        # 进度条1（总进度）
        self.bar1_label = Label(self.root, text='总进度：')
        self.bar1_label.place(x=10, y=50)
        self.bar1_canvas = Canvas(self.root, width=400, height=22, bg="white")
        self.bar1_fill = self.bar1_canvas.create_rectangle(1.5, 1.5, 0, 50, width=0, fill="green")
        self.bar1_canvas.place(x=10, y=75)
        self.bar1_percent_label = Label(self.root, text='')
        self.bar1_percent_label.place(x=430, y=75)

        # 进度条2（分进度）
        self.bar2_label = Label(self.root, text='分进度：')
        self.bar2_label.place(x=10, y=100)
        self.bar2_canvas = Canvas(self.root, width=400, height=22, bg="white")
        self.bar2_fill = self.bar2_canvas.create_rectangle(1.5, 1.5, 0, 50, width=0, fill="green")
        self.bar2_canvas.place(x=10, y=125)
        self.bar2_percent_label = Label(self.root, text='')
        self.bar2_percent_label.place(x=430, y=125)

        # 底部按钮
        self.hang_button = Button(self.root, text='暂停', command=self.toggle_pause)
        self.hang_button.place(x=100, y=160)
        self.settings_button = Button(self.root, text='打开设置界面', command=self.show_settings_page)
        self.settings_button.place(x=140, y=160)
        self.open_dir_button = Button(self.root, text='打开保存目录', command=self.open_save_dir)
        self.open_dir_button.place(x=230, y=160)
        self.text_button = Button(self.root, text='显示详情信息', command=self.toggle_text_widget)
        self.text_button.place(x=10, y=160)

        self.whole_num_label = Label(self.root, text='')
        self.whole_num_label.place(x=350, y=165)

        self.root.geometry('500x200')

    def toggle_pause(self):
        """暂停/继续转换"""
        if self.confirm_button['state'] == DISABLED:  # 转换进行中
            self.hang_flag = not self.hang_flag
            self.hang_flag_multi.value=[1,0][self.hang_flag_multi.value]
            self.hang_button['text'] = '继续' if self.hang_flag else '暂停'

    def open_save_dir(self):
        """在资源管理器中打开保存目录"""
        t=self.config.save_path.replace("/", "\\")
        os.system(f'start explorer {t}')

    def toggle_text_widget(self):
        """显示/隐藏详细日志文本框"""
        if self.show_text:
            self.text_widget.destroy()
            self.text_button['text'] = '显示详情信息'
            self.show_text = False
            self.root.geometry('500x200')
        else:
            self.root.geometry('500x400')
            self.text_widget = Text(self.root, width=67, height=14)
            self.text_button['text'] = '关闭详情信息'
            self.text_widget.place(x=10, y=200)
            if self.log_text:
                self.text_widget.insert(END, self.log_text)
                self.text_widget.see(END)
            self.show_text = True

    def on_closing(self):
        """窗口关闭事件处理"""
        if not (self.confirm_button is None) and self.confirm_button['state'] == DISABLED:  # 任务进行中
            if not self.hang_flag:
                self.hang_flag = True
                self.hang_flag_multi.value=1
                self.hang_button['text'] = '继续'
            if MessageBox(0, "任务进行中，是否退出？", "提示", MB_YESNO) == 6:
                self.stop_flag = True
                self.stop_flag_multi.value = 1
                self.root.destroy()
            else:
                self.hang_flag = False
                self.hang_flag_multi.value = 0
                self.hang_button['text'] = '暂停'
        else:
            self.root.destroy()
        # 清空所有临时文件
        for i in os.listdir(self.tempfs):
            try:
                os.remove(os.path.join(self.tempfs, i))
            except:
                pass


    # ------------------------------ 核心转换逻辑 ------------------------------
    def start_conversion(self):
        """开始转换的入口（由按钮或回车触发）"""
        if self.confirm_button['state'] == DISABLED:
            return
        thread_it(self._conversion_thread)

    def _conversion_thread(self):
        """转换线程的主函数"""
        try:
            # 禁用界面控件
            self.input_entry['state'] = DISABLED
            self.confirm_button['state'] = DISABLED
            self.settings_button['state'] = DISABLED
            self.reset_progress_bars()

            root_dir = self.input_entry.get().strip()
            if not root_dir:
                self._finish_conversion()
                return
            # 去除末尾分隔符
            root_dir = root_dir.rstrip('\\/')

            self.log(f"{time.asctime()}\n{root_dir}\n\n")
            if not os.path.isdir(root_dir):
                self.log('目录地址不正确\n')
                self._finish_conversion()
                return

            # 1. 扫描所有符合条件的子文件夹
            self.valid_folders = []
            self._scan_folders(root_dir, '')

            # 2. 过滤掉已经存在PDF的项
            self._filter_existing_pdfs()

            # 3. 检测系列
            series_dict={}
            if self.use_series_var.get()==1:
                series_dict,self.valid_folders = find_series_in_folders(self.valid_folders)
                # 将系列信息加入日志
                self.log('将制作的内容整理：\n')
                for folder_path, pdf_name in self.valid_folders:
                    self.log(f"{pdf_name}\n")
            if series_dict:
                self.log('\n系列项目：\n')
                for series_name, path_list in series_dict.items():
                    self.log(f"【{series_name}】\n")
                    for p in path_list:
                        self.log(f"\t{p}\n")
                    # 检查系列总PDF是否已存在
                    if os.path.exists(os.path.join(self.config.save_path, series_name + ".pdf")):
                        self.log(f"{series_name}.pdf 已存在，跳过\n\n")
                        del series_dict[series_name]

            self.total_count = len(self.valid_folders) + sum([len(v) for v in series_dict.values()])

            self.whole_num_label.config(text=f"非系列{len(self.valid_folders)}本 | {len(series_dict)}个系列")

            if self.total_count == 0:
                self.log('没有需要转换的文件夹\n')
                self._finish_conversion()
                return

            # 4. 开始逐个转换
            self.current_index = 0
            for path, pdf_name in self.valid_folders:
                self._update_total_progress(pdf_name)
                result = self._folder_to_pdf(path, pdf_name)
                self.current_index += 1
                self._update_total_progress(pdf_name)
                if result == 3:  # 存储空间不足等错误
                    continue

            if series_dict:
                for series_name, path_list in series_dict.items():
                    self._update_total_progress(f"{series_name} [0/{len(path_list)}]")
                    result = self._folder_to_pdf(path_list, series_name)
                    if result == 3:
                        continue
                    # 总进度在内部已更新

            self.log(f"\n{time.asctime()}\n==================================\n")

        except Exception as e:
            # 捕获异常并记录
            self.log('\n==================================\n发生错误：\n')
            if self.current_pic:
                self.log(f'错误时进度在：{self.current_pic}\n')
            if self.pdf_doc:
                self.pdf_doc.close()
            self.log(traceback.format_exc())
            MessageBox(0, "发生一个错误，请查看日志文件", "提醒", MB_ICONASTERISK)
        finally:
            # 保存日志到文件
            self._save_log_to_file()
            self._finish_conversion()

    def _scan_folders(self, current_path, inherited_pdf_name):
        """
        递归扫描文件夹，将符合条件的加入 valid_folders
        inherited_pdf_name 用于传递上层匹配到的系列名
        """
        # 检查当前目录名是否符合正则
        dir_name = get_dir_name(current_path)
        if re.search(self.config.re_pattern, dir_name):
            inherited_pdf_name = dir_name

        # 获取子项
        try:
            items = os.listdir(current_path)
        except PermissionError:
            return

        # 先递归子文件夹
        for item in items:
            full = os.path.join(current_path, item)
            if os.path.isdir(full):
                self._scan_folders(full, inherited_pdf_name)

        # 判断当前文件夹内图片数量是否达标
        image_count = sum(1 for f in items if is_image_file(os.path.join(current_path, f)))
        if image_count >= self.config.min_pic_num:
            pdf_name = inherited_pdf_name if inherited_pdf_name else dir_name
            self.valid_folders.append([current_path, pdf_name])

    def _filter_existing_pdfs(self):
        """从 valid_folders 中移除已经存在同名 PDF 的项"""
        filtered = []
        seen_names = set()
        for path, name in self.valid_folders:
            pdf_path = os.path.join(self.config.save_path, name + ".pdf")
            if os.path.exists(pdf_path) and name not in seen_names:
                self.log(f"{name}.pdf 已存在\n")
            else:
                filtered.append([path, name])
                seen_names.add(name)
        self.valid_folders = filtered

    def _folder_to_pdf(self, folder_input, pdf_name):
        """
        将文件夹（或文件夹列表）转换为 PDF
        folder_input: 可以是单个路径字符串，也可以是路径列表（系列）
        返回值：0成功，1文件夹不存在，3存储空间不足等错误
        """
        self.log(f"{pdf_name}\n")
        start_time = time.time()
        self.hang_time = 0

        # 确定要处理的路径列表
        if isinstance(folder_input, str):
            path_list = [folder_input]
        else:
            path_list = folder_input

        # 检查所有路径是否存在
        for p in path_list:
            if not os.path.isdir(p):
                return 1

        # 创建空白 PDF
        self.pdf_doc = fitz.open()
        total_old_size = 0
        total_new_size = 0
        self.log(f'由于进程数={self.config.multi_num}，将在子进程运行，可能没有日志输出\n')
        if len(path_list) > 1:
            # 系列模式：多个文件夹
            for idx, folder in enumerate(path_list):
                image_files = get_image_files(folder)
                if not image_files:
                    continue
                self.log(f"排序演示 {image_files[:max(len(image_files)//10, 15)]}……\n")
                self.log('彩色页： ')
                if self.config.multi_num <= 1:
                    total_old_size, total_new_size, self.pdf_doc, pic_count = self._insert_images_to_pdf(
                        folder, image_files, total_old_size, total_new_size, self.pdf_doc)
                else:
                    total_old_size, total_new_size, self.pdf_doc, pic_count = self._insert_images_to_pdf_multi(
                        folder, image_files, total_old_size, total_new_size, self.pdf_doc)
                self.current_index += 1
                self._update_total_progress(f"{pdf_name} [{idx+1}/{len(path_list)}]")
                if pic_count == 0:
                    return 3
                # 记录警告：图片数与文件数不符
                self._check_image_count(folder, pic_count, pdf_name)
        else:
            # 单文件夹模式
            folder = path_list[0]
            image_files = get_image_files(folder)
            if not image_files:
                return 3
            self.log(f"排序演示 {image_files[:max(len(image_files)//10, 15)]}……\n")
            self.log('彩色页： ')
            if self.config.multi_num<=1:
                total_old_size, total_new_size, self.pdf_doc, pic_count = self._insert_images_to_pdf(
                    folder, image_files, total_old_size, total_new_size, self.pdf_doc)
            else:
                total_old_size, total_new_size, self.pdf_doc, pic_count=self._insert_images_to_pdf_multi(
                    folder, image_files, total_old_size, total_new_size, self.pdf_doc)

            if pic_count == 0:
                return 3
            self._check_image_count(folder, pic_count, pdf_name)

        self.log(f"\n体积变化：{total_old_size//1024**2}MB → {total_new_size//1024**2}MB\n")
        if not self._save_pdf(self.pdf_doc, pdf_name):
            return 3

        elapsed = int(time.time() - start_time) - self.hang_time
        self.log(f"历时{elapsed}秒\n\n")
        return 0

    def _insert_images_to_pdf(self, folder, image_list, old_size_sum, new_size_sum, pdf_doc):
        """
        将图片列表插入 PDF 文档
        返回 (old_sum, new_sum, pdf_doc, 实际处理的图片数量)
        """
        processed = 0
        for idx, img_name in enumerate(image_list):
            self.current_pic = img_name
            self._update_sub_progress(len(image_list), idx, img_name)

            # 压缩图片
            temp_path, old_size, new_size = self._compress_image(folder, img_name)
            if new_size is None:
                os.remove(temp_path)
                return old_size_sum, new_size_sum, pdf_doc, 0

            old_size_sum += old_size
            new_size_sum += new_size

            # 插入到 PDF
            img_doc = fitz.open(temp_path)
            pdf_bytes = img_doc.convertToPDF()
            temp_pdf = fitz.open("pdf", pdf_bytes)
            pdf_doc.insertPDF(temp_pdf)
            temp_pdf.close()
            img_doc.close()

            # 删除临时文件
            try:
                os.remove(temp_path)
            except:
                pass

            self._update_sub_progress(len(image_list), idx + 1, img_name)
            processed += 1

        return old_size_sum, new_size_sum, pdf_doc, processed

    def _compress_image(self, folder, img_name):
        """
        压缩单张图片，返回 (临时文件路径, 原大小, 新大小)
        如果失败，新大小为 None
        """
        img_path = os.path.join(folder, img_name)
        img = Image.open(img_path)
        old_size = os.path.getsize(img_path)

        # 判断是否为彩色
        if is_color_image(img):
            self.log(f"{img_name} ")
            quality = self.config.color_img_quality
            temp_path = os.path.join(self.tempfs, img_name[:img_name.rfind('.')] + '_resize.jpg')
            new_size = self._resave_image(img, temp_path, quality)
        else:
            # 灰度图：尝试逐步降低质量直到满足大小
            quality = 90
            step = 5
            temp_path = os.path.join(self.tempfs, img_name[:img_name.rfind('.')] + '_resize.jpg')
            new_size = old_size
            while new_size > self.config.min_ram_size and quality > 30:
                new_size = self._resave_image(img, temp_path, quality)
                if new_size is None:
                    break
                quality -= step
            # 如果从未压缩过，至少压缩一次以确保格式统一
            if quality == 90:
                new_size = self._resave_image(img, temp_path, 90)

        img.close()
        return temp_path, old_size, new_size

    def _resave_image(self, img, save_path, quality):
        """以指定质量保存图片为 JPEG，返回文件大小；失败返回 None"""
        try:
            if img.mode != 'RGB':
                img = img.convert('RGB')
            img.save(save_path, quality=quality, format='JPEG')
            return os.path.getsize(save_path)
        except:
            self.log(traceback.format_exc() + '\n')
            return None

    def _save_pdf(self, pdf_doc, pdf_name):
        """保存 PDF 到目标路径，返回是否成功"""
        try:
            pdf_path = os.path.join(self.config.save_path, pdf_name + ".pdf")
            pdf_doc.save(pdf_path)
            pdf_doc.close()
            return True
        except:
            pdf_doc.close()
            self.log('系统储存空间不足或保存路径有误！\n\n')
            try:
                os.remove(pdf_path)
            except:
                self.log(traceback.format_exc())
            return False

    def _check_image_count(self, folder, processed_count, pdf_name):
        """检查文件夹内图片总数与处理数是否一致，不一致则记录警告"""
        all_files = os.listdir(folder)
        image_count = sum(1 for f in all_files if is_image_file(os.path.join(folder, f)))
        if image_count != processed_count:
            self.warning_log += f"值:1  目标:{pdf_name} {folder}\n"
        self.log(f"\n文件夹内总图片数：{image_count}\n")
        self.log(f"排序后总文件数：{len(all_files)}\n")
        self.log(f"输出的总图片数：{processed_count}\n")

    # ------------------------------ 多进程部分 ------------------------------
    def _insert_images_to_pdf_multi(self, folder, image_list, old_size_sum, new_size_sum, pdf_doc):
        self.sub_current=0
        self.sub_total=len(image_list)
        self.stop_flag_multi.value=0          # 子进程手动设置为开启状态
        self.sub_results.clear()

        self.inqueue=Queue()
        for idx, img_name in enumerate(image_list):
            self.inqueue.put(img_name)
        self.outqueue=Queue()
        # 创建并启动子进程
        for imp in range(self.config.multi_num):
            p = Process(
                target=deal_image_multi,
                args=(imp,self.inqueue, self.outqueue,self.stop_flag_multi, self.hang_flag_multi, folder,self.tempfs, self.config.color_img_quality, self.config.min_ram_size)
            )
            p.daemon = True  # 主进程退出时子进程自动终止
            self.processes.append(p)
            p.start()

        # 轮询直到进程全部停止
        self._poll_output_queue()


        if self.sub_current != self.sub_total:
            for img_name in image_list:
                temp_path = os.path.join(self.tempfs, img_name[:img_name.rfind('.')] + '_resize.jpg')
                # 删除临时文件
                try:os.remove(temp_path)
                except:pass
            return old_size_sum, new_size_sum, pdf_doc, 0
        else:
            for res in self.sub_results:
                img_name, old_size, new_size,iscolor,imp = res
                old_size_sum+=old_size
                new_size_sum+=new_size
            for img_name in image_list:
                temp_path = os.path.join(self.tempfs, img_name[:img_name.rfind('.')] + '_resize.jpg')
                # 插入到 PDF
                img_doc = fitz.open(temp_path)
                pdf_bytes = img_doc.convertToPDF()
                temp_pdf = fitz.open("pdf", pdf_bytes)
                pdf_doc.insertPDF(temp_pdf)
                temp_pdf.close()
                img_doc.close()

                # 删除临时文件
                try:os.remove(temp_path)
                except:pass
            return old_size_sum, new_size_sum, pdf_doc, self.sub_total


    def _poll_output_queue(self):
        """每隔100ms检查 out_queue 中是否有新结果，更新界面"""
        # 如果所有进程停止，那么退出
        alive=sum([1 for p in self.processes if p.is_alive()])
        while alive:
            try:
                # 非阻塞获取所有可用结果（只计数）
                if self.stop_flag_multi.value==0:
                    result = self.outqueue.get_nowait()
                    img_name, old_size, new_size,iscolor,imp=result
                    # 如果有一个操作失败，那么所有操作全部撤销
                    if new_size is None:
                        self.stop_flag_multi.value=1
                        continue
                    self.sub_current+=1
                    self._update_sub_progress(self.sub_total,self.sub_current,img_name)
                    if iscolor:self.log(f"{img_name} ")
                    self.sub_results.append(result)
            except qEmpty:
                pass
            # 检查是否所有任务已完成
            if self.sub_current >= self.sub_total:
                # 可以在这里做清理（如等待子进程自然结束，但因为是daemon，退出主进程时会自动终止）
                self.stop_flag_multi.value=1
            alive = sum([1 for p in self.processes if p.is_alive()])

    # ------------------------------ 进度更新与日志 ------------------------------
    def reset_progress_bars(self):
        """重置进度条"""
        self.bar1_canvas.coords(self.bar1_fill, (0, 0, 0, 50))
        self.bar1_percent_label.config(text='')
        self.bar2_canvas.coords(self.bar2_fill, (0, 0, 0, 50))
        self.bar2_percent_label.config(text='')

    def _update_total_progress(self, title):
        """更新总进度条"""
        if self.total_count == 0:
            return
        percent = self.current_index / self.total_count
        width = int(self.bar1_canvas['width']) * percent
        self.bar1_canvas.coords(self.bar1_fill, (0, 0, width, 50))
        self.bar1_label.config(text=f'总进度：{title}')
        self.bar1_percent_label.config(text=f'{percent*100:.2f}%')
        self.root.update()
        self._check_pause()

    def _update_sub_progress(self, total, current, title):
        """更新分进度条"""
        if total == 0:
            return
        percent = current / total
        width = int(self.bar2_canvas['width']) * percent
        self.bar2_canvas.coords(self.bar2_fill, (0, 0, width, 50))
        self.bar2_label.config(text=f'分进度：{title}')
        self.bar2_percent_label.config(text=f'{percent*100:.2f}%')
        self.root.update()
        self._check_pause()

    def _check_pause(self):
        """检查暂停标志，若暂停则循环等待"""
        while self.hang_flag and not self.stop_flag:
            time.sleep(1)
            self.hang_time += 1

    def log(self, message):
        """记录日志并更新界面（如果详情窗口打开）"""
        # print(message, end='')  # 如需控制台输出可取消注释
        self.log_text += message
        if self.show_text:
            self.text_widget.insert(END, message)
            self.text_widget.see(END)

    def _save_log_to_file(self):
        """将日志和警告写入文件"""
        if not os.path.exists('log'):
            os.mkdir('log')
        now = time.localtime()
        filename = f"log/{now.tm_year}-{now.tm_mon}-{now.tm_mday}-{now.tm_hour}-{now.tm_min}.txt"
        with open(filename, 'w', encoding='utf-8') as f:
            if self.warning_log:
                f.write('【可能存在的风险制品警告】\n')
                f.write(self.warning_log)
                f.write('\n++++++++++++++++++++++++\n\n')
            f.write(self.log_text)

    def _finish_conversion(self):
        """转换结束，恢复界面"""
        self.input_entry['state'] = NORMAL
        self.confirm_button['state'] = NORMAL
        self.settings_button['state'] = NORMAL
        self.hang_flag = False
        self.hang_flag_multi.value=0
        self.hang_button['text'] = '暂停'

    def __del__(self):
        try:
            if self.pdf_doc:
                self.pdf_doc.close()
        except:pass



# ------------------------------ 程序入口 ------------------------------
if __name__ == '__main__':
    app = ImageToPdfApp()