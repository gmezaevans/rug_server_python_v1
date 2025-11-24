import sys
from rug_scraper.config import load_config
from rug_scraper.rug_bot import RUGBot


def main():
    cfg = load_config()
    # Para grabar acciones manuales, forzamos navegador visible
    bot = RUGBot(headless=False, base_url=cfg.rug_base_url, login_url=cfg.rug_login_url, chrome_binary=cfg.chrome_binary, record=True, skip_menu=cfg.skip_menu)
    try:
        bot.go(cfg.rug_login_url)
        print("Grabación iniciada. Realiza tus acciones en el navegador (login, ir a Consulta, llenar criterios, Buscar, etc.).")
        print("Cuando termines, vuelve a esta consola y presiona Enter para finalizar y guardar.")
        input()
        bot.save_recording('manual_session')
        print("Grabación guardada en carpeta ./snapshots con prefijo de timestamp.")
    finally:
        bot.close()


if __name__ == "__main__":
    sys.exit(main())