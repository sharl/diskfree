# -*- coding: utf-8 -*-
from dataclasses import asdict, dataclass
import ctypes
import os
import threading
import time

from PIL import Image
from pystray import Icon, Menu, MenuItem
import darkdetect as dd

from DrivesInfo import DrivesInfo
from config import Config
from utils import resource_path


TITLE = 'diskfree'
INTERVAL = 5
PreferredAppMode = {
    'Light': 0,
    'Dark': 1,
}
# https://github.com/moses-palmer/pystray/issues/130
ctypes.windll['uxtheme.dll'][135](PreferredAppMode[dd.theme()])
THEMES = {
    'Default': {
        'color': 'White',
        'used': 'Blue',
        'free': 'Magenta',
        'outline': 'Red',
        'begin': 0,
    },
    'Pacman': {
        'color': 'Yellow',
        'used': 'Yellow',
        'free': 'Black',
        'outline': None,
        'begin': 180 + 45,
    },
}


@dataclass
class Setting:
    theme: str
    enables: dict


def getVersion():
    v = 'test'
    try:
        with open(resource_path('Assets/version.txt')) as fd:
            v = fd.read().strip().removeprefix('v')
    except Exception:
        pass
    return v


class Drive:
    def __init__(self, drive):
        self.drive = drive

        image = Image.new('RGB', (1, 1))
        menu = Menu(
            MenuItem(f'{TITLE} {getVersion()}', self.open, default=True),
        )
        self.app = Icon(name=self.drive, title=self.drive, icon=image, menu=menu)
        # print('init', self.drive)

    def update(self, title, image):
        self.app.title = title
        self.app.icon = image

    def open(self):
        os.startfile(self.drive)

    def stopApp(self):
        self.app.stop()


class DiskFree:
    def __init__(self):
        self.stop_event = threading.Event()
        self.config = Config(TITLE)

        self.theme = list(THEMES)[0]
        self.drives = DrivesInfo(THEMES[self.theme])

        # update enables
        self.drives.update()
        self.enable_drives = {
            drive: True for drive in self.drives.drive_letters
        }
        self.drive_threads = {}

        image = Image.open(resource_path('Assets/sample.ico'))
        theme_menu = []
        for theme in THEMES:
            theme_menu.append(
                MenuItem(theme, self.set_theme, checked=lambda x: str(x) == self.theme),
            )
        enable_menu = []
        for drive in self.drives.drive_letters:
            enable_menu.append(
                MenuItem(
                    drive,
                    self.toggle_enables,
                    checked=lambda item: self.enable_drives[str(item)],
                    visible=lambda item: self.is_visible(str(item)),
                )
            )
        main_menu = Menu(
            MenuItem(f'{TITLE} {getVersion()}', lambda: False),
            Menu.SEPARATOR,
            MenuItem('Theme', Menu(*theme_menu)),
            Menu.SEPARATOR,
            MenuItem('Monitor Drives', Menu(*enable_menu)),
            Menu.SEPARATOR,
            MenuItem('Exit', self.stopApp),
        )
        self.app = Icon(name=TITLE, title=TITLE, icon=image, menu=main_menu)
        self.load_config()

    def load_config(self):
        try:
            setting = Setting(**self.config.load())
            self.theme = setting.theme
            self.enable_drives = setting.enables
        except TypeError:
            pass

    def save_config(self):
        setting = Setting(
            theme=self.theme,
            enables=self.enable_drives,
        )
        self.config.save(asdict(setting))

    def set_theme(self, _, item):
        self.theme = str(item)
        self.drives.set_theme(THEMES[self.theme])
        self.save_config()

    def toggle_enables(self, _, item):
        drive = str(item)
        self.enable_drives[drive] = not self.enable_drives[drive]
        self.save_config()

    def is_visible(self, item):
        drive = str(item)
        return drive in self.drives.info and self.drives.info[drive]

    def monitor(self):
        while not self.stop_event.is_set():
            begin = time.perf_counter()

            self.drives.update()

            for drive in self.drives.drive_letters:
                i = self.drives.info[drive]
                if i:
                    if self.enable_drives[drive]:
                        title = f'{drive} {i.used / i.total:.2%}'
                        image = self.drives.pie[drive]
                        if drive not in self.drive_threads:
                            self.drive_threads[drive] = Drive(drive)
                            threading.Thread(name=drive, target=self.drive_threads[drive].app.run, daemon=True).start()
                        self.drive_threads[drive].update(title, image)
                    else:
                        if drive in self.drive_threads:
                            self.drive_threads[drive].stopApp()
                else:
                    if drive in self.drive_threads:
                        self.drive_threads[drive].stopApp()

            # clean up
            thread_names = [th.name for th in threading.enumerate()]
            for drive in self.drive_threads.copy():
                if drive not in thread_names:
                    del self.drive_threads[drive]

            # print('dirve_threads', self.drive_threads)

            self.app.update_menu()

            elapsed = time.perf_counter() - begin
            sleep_time = max(0, INTERVAL - elapsed)
            if self.stop_event.wait(sleep_time):
                break

    def stopApp(self):
        self.stop_event.set()

        for drive in self.drive_threads:
            self.drive_threads[drive].stopApp()

        self.app.stop()
        self.save_config()

    def runApp(self):
        self.stop_event.clear()
        threading.Thread(name='monitor', target=self.monitor, daemon=True).start()
        self.app.run()


if __name__ == '__main__':
    DiskFree().runApp()
