import cv2

from ok import Logger, find_color_rectangles
from src.task.DomainTask import DomainTask
from src.task.task_icons import task_icon

logger = Logger.get_logger(__name__)

FORGERY_NAMES = {
    1: '午夜的追忆', 2: '午夜的暴雨', 3: '午夜的污羽', 4: '午夜的轰燃', 5: '午夜的低鸣',
    6: '陨翼云渊', 7: '静灭云渊', 8: '裂斩云渊', 9: '碎蚀云渊', 10: '沉熄云渊',
    11: '荒萎旧殿', 12: '残照终课', 13: '灾逆旧殿', 14: '虚诞终课', 15: '余烬终课',
    16: '赦罪庭园', 17: '浸礼海渊', 18: '赞颂庭园',
    21: '熔毁废都', 22: '旋雾之森', 23: '侵蚀废都', 24: '流月之森', 25: '欲燃之森',
}


class ForgeryTask(DomainTask):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.name = '⚒️ Forgery Challenge'
        self.icon = task_icon('forgery')
        self.group_name = 'Daily Activities'
        self.group_icon = task_icon('category-daily')
        self.description = 'Farms the selected Forgery Challenge. Must be able to teleport (F2).'
        self.support_schedule_task = True
        self.default_config = {
            'Which Forgery Challenge to Farm': 1,  # starts with 1
        }
        self.config_description = {
            'Which Forgery Challenge to Farm': 'The Forgery Challenge number in the F2 list.',
        }
        self.stamina_once = 40
        self.structure = [5, 5, 5, 5, 5]
        self.total_number = sum(self.structure)
        self.material_mat = None

    def run(self):
        super().run()
        self.make_sure_in_world()
        self.farm_forgery()

    def farm_forgery(self, daily=False, used_stamina=0, config=None):
        if daily:
            must_use = 180 - used_stamina
        else:
            must_use = 0
        if config is None:
            config = self.config
        serial = config.get('Which Forgery Challenge to Farm', 1)

        def teleport_once():
            self.teleport_into_domain(serial, daily)

        self.farm_domain_with_recovery_loop(must_use, teleport_once)

    def purification_material(self):
        self.send_key("esc")
        self.sleep(1)
        self.click_relative(0.62, 0.7)
        self.sleep(1)
        box = self.box_of_screen(243 / 2560, 162 / 1440, 928 / 2560, 559 / 1440, name='ascension_materials')
        self.draw_boxes(box.name, box)
        self.wait_book()
        if self.material_mat is not None and \
            (target := self.wait_until(lambda: self.find_one(template=self.material_mat, box=box, threshold=0.7), time_out=1)):
            self.click_box(target, after_sleep=1)
        self.click_relative(0.75, 0.90, after_sleep=1)
        self.ensure_main()

    def _select_forgery_by_name(self, serial_number):
        name = FORGERY_NAMES.get(serial_number)
        if not name or getattr(self, 'game_lang', None) != 'zh_CN':
            return False
        for attempt in range(12):
            matches = self.ocr(0.42, 0.20, 0.65, 0.90, match=name)
            if matches:
                title = matches[0]
                ty = title.y + title.height / 2
                buttons = self._book_proceed_buttons()
                row_btn = min(
                    (b for b in buttons if abs((b.y + b.height / 2) - ty) < self.height * 0.06),
                    key=lambda b: abs((b.y + b.height / 2) - ty),
                    default=None,
                )
                if row_btn is not None:
                    self.click(row_btn, after_sleep=1)
                else:
                    self.click_relative(0.91, ty / self.height, after_sleep=1)
                self._wait_book_destination(serial_number, self.structure)
                return True
            self.scroll_relative(0.50, 0.35, -6)
            self.sleep(0.5)
        return False

    def teleport_into_domain(self, serial_number, daily=False):
        self.open_boss_book('ningsu')
        self.info_set('Teleport to Forgery Challenge', serial_number - 1)
        if serial_number > self.total_number:
            raise IndexError(self.tr('Index out of range, max is {total_number}').format(total_number=self.total_number))
        if not self._select_forgery_by_name(serial_number):
            self.click_on_book_target(serial_number, self.total_number, self.structure)
        if not self.find_one('team_start_challenge'):
            self.click(0.891, 0.910, after_sleep=1)
        self.click_team_challenge()
        self.wait_in_team_and_world(time_out=self.teleport_timeout)

    def get_material_mat(self):
        min_width = self.width_of_screen(80 / 2560)
        min_height = self.height_of_screen(80 / 1440)
        box = self.box_of_screen(2205 / 2560, 566 / 1440, 2357 / 2560, 984 / 1440)
        self.draw_boxes(box.name, box)
        material_boxes = find_color_rectangles(self.frame, material_box_color, min_width, min_height,
                                               box=box, threshold=0.6)
        if material_boxes:
            box_start = self.width_of_screen(20 / 2560)
            box_len = self.width_of_screen(90 / 2560)
            target = min(material_boxes, key=lambda box: box.y)
            logger.info(f"Found {len(material_boxes)} material boxes, selected target at y={target.y}")
            mat_box = target.copy(box_start, box_start, box_len - target.width, box_len - target.height, 'material_mat')
            self.draw_boxes(mat_box.name, mat_box)
            self.material_mat = cv2.resize(mat_box.crop_frame(self.frame), None,
                                           fx=1.1, fy=1.1, interpolation=cv2.INTER_LINEAR)


material_box_color = {
    'r': (45, 75),  # Red range
    'g': (45, 75),  # Green range
    'b': (45, 75)  # Blue range
}
