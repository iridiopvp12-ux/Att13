# att/main.py (FINAL - --onefile + AppData com dados iniciais)

import sys
import os
import FreeSimpleGUI as sg
from pathlib import Path
import json
import traceback
import shutil  

APP_NAME = "MeuAppFiscal" 



def get_app_data_path() -> Path:
    """
    Retorna o caminho para a pasta de dados do aplicativo em AppData\Roaming.
    Cria a pasta se ela não existir.
    """
    try:
        # C:\Users\<username>\AppData\Roaming\APP_NAME
        app_data_dir = Path(os.environ['APPDATA']) / APP_NAME
        app_data_dir.mkdir(parents=True, exist_ok=True)
        return app_data_dir
    except Exception as e:
        sg.popup_error(f"Erro Crítico: Não foi possível criar o diretório de dados em AppData.\n{e}", title="Erro de Permissão")
        sys.exit(1)


def get_resource_path(relative_path: str) -> Path:
    """
    Retorna o caminho para um recurso BUNDLED (read-only).
    Funciona em dev (.py) e no .exe --onefile.
    """
    try:
        if getattr(sys, 'frozen', False):
            # Modo Frozen (EXE) - busca na pasta temporária _MEIPASS
            base_path = Path(sys._MEIPASS)
        else:
            # Modo Script (.py) - busca na pasta raiz do projeto
            base_path = Path(__file__).resolve().parent
        
        return base_path / relative_path
    except Exception as e:
        sg.popup_error(f"Erro Crítico: Não foi possível localizar o caminho do recurso.\n{e}", title="Erro de Recurso")
        sys.exit(1)
# Fim get_resource_path
DATA_PATH = get_app_data_path()
db_usuarios_path = DATA_PATH / 'database_usuarios.json'
db_empresas_path = DATA_PATH / 'database.db'


config_path = get_resource_path('config.json')

# Adiciona o diretório atual ao sys.path em modo script
if not getattr(sys, 'frozen', False):
    sys.path.insert(0, str(Path(__file__).resolve().parent))


def initialize_data_files():
    """
    Verifica se os arquivos de dados existem em AppData.
    Se não existirem, copia a "versão mestre" (de dentro do .exe) para lá.
    """
    
    # --- database_usuarios.json ---
    if not db_usuarios_path.exists():
        print(f"'database_usuarios.json' não encontrado em AppData. Copiando versão mestre...")
        try:
            master_db_user = get_resource_path('database_usuarios.json')
            shutil.copy2(master_db_user, db_usuarios_path)
            print("Cópia concluída.")
        except Exception as e:
            sg.popup_error(f"Erro fatal ao copiar 'database_usuarios.json' mestre.\n{e}", title="Erro de Instalação")
            sys.exit(1)

    # --- database.db ---
    if not db_empresas_path.exists():
        print(f"'database.db' não encontrado em AppData. Copiando versão mestre...")
        try:
            master_db = get_resource_path('database.db')
            shutil.copy2(master_db, db_empresas_path)
            print("Cópia concluída.")
        except Exception as e:
            sg.popup_error(f"Erro fatal ao copiar 'database.db' mestre.\n{e}", title="Erro de Instalação")
            sys.exit(1)

# Tenta importar os módulos principais
try:
    from app.app_controller import AppController
    from app.config import ConfigLoader
except ImportError as e:
    sg.popup_error(f"Erro fatal: Não foi possível importar os módulos principais.\n"
                   f"Detalhe do erro: {e}\n{traceback.format_exc()}",
                   title="Erro de Importação")
    sys.exit(1)
# ... (outros imports)

if __name__ == "__main__":
    config = None
    try:

        initialize_data_files()
        
        icons_path = None # Definir se houver ícones
        
        config = ConfigLoader(
            config_path=config_path,  # config.json (de dentro do .exe)
            db_usuarios_path=db_usuarios_path, # database_usuarios.json (de AppData)
            icons_path=icons_path, 
            base_path=DATA_PATH, # Pasta de dados (AppData)
            db_empresas_path=db_empresas_path # database.db (de AppData)
        )

        # Aplica o tema
        theme_def = config.theme_definition
        if theme_def and isinstance(theme_def, dict):
            sg.theme_add_new(config.theme_name, theme_def)
            sg.theme(config.theme_name)
        else:
            print(f"Aviso: Definição do tema '{config.theme_name}' inválida ou ausente no config.json. Usando tema padrão.")
        
        # Instancia e roda o controlador principal
        controller = AppController(config)
        controller.run()

    except FileNotFoundError as e:
        sg.popup_error(f"Erro fatal: Arquivo de recurso não encontrado:\n{e}\n"
                       f"Verifique se o arquivo foi incluído no PyInstaller.\n"
                       f"O aplicativo será encerrado.", title="Erro de Recurso")
        print(traceback.format_exc())
        sys.exit(1)
    except json.JSONDecodeError as e:
        sg.popup_error(f"Erro fatal ao ler o arquivo JSON:\n{config_path}\n\n"
                       f"Verifique se o JSON está formatado corretamente.\nDetalhe: {e}", title="Erro de Configuração")
        print(traceback.format_exc())
        sys.exit(1)
    except Exception as e:
        sg.popup_error(f"Erro inesperado na inicialização:\n{e}\n\n{traceback.format_exc()}", title="Erro Fatal")
        print(traceback.format_exc())
        sys.exit(1)