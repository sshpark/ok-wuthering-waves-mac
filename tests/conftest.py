import sys
import pytest

if sys.platform != 'win32':
    collect_ignore = [
        'test_cloud_cursor_page_lifecycle.py',
        'test_globals_cloud_switch.py',
    ]


@pytest.fixture(autouse=True, scope='module')
def _reset_app_translator():
    from ok import og
    old_app = getattr(og, 'app', None)
    yield
    og.app = old_app
