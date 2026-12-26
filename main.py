if __name__ == '__main__':
    import multiprocessing
    multiprocessing.freeze_support()

    import logging
    import os
    import sys

    if getattr(sys, 'frozen', False):
        os.chdir(os.path.dirname(os.path.abspath(sys.executable)))

    import pyappify

    # Older CMD-only updaters write only inside data/apps/ok-ww.
    if hasattr(pyappify, 'install_portable_launcher') and pyappify.is_package_install():
        try:
            pyappify.install_portable_launcher()
        except (OSError, RuntimeError, ValueError) as error:
            logging.warning("Unable to install the portable launcher. The CMD still works. %s", error)

    from config import config
    from ok import OK

    ok = OK(config)
    ok.start()
