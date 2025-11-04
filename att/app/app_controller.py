# att/app/app_controller.py

import sys
import FreeSimpleGUI as sg
from pathlib import Path
import json
from typing import List, Optional, Any
import traceback

# --- Bloco de Segurança de Importação ---
project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

# --- Importações da Estrutura da Aplicação (usando 'app.') ---
try:
    from app.config import ConfigLoader
    from app.auth import AuthManager
    from app.ui.login_window import LoginWindow
    from app.ui.menu_window import MenuWindow
    from app.ui.analyzer_window import AnalyzerWindow
    from app.ui import analyzer_industrias_window
    from app.ui.admin_window import AdminWindow
    from app.ui import automacao_window
    from app.ui.admin_menu_window import AdminMenuWindow
    from app.ui import sped_filter_window

except ImportError as e:
    sg.popup_error(f"Erro crítico de importação no Controlador:\n{e}\n\n"
                   f"Verifique as dependências e a estrutura de pastas.\n"
                   f"Python Path atual: {sys.path}",
                   title="Erro de Importação")
    print(f"Erro de importação no app_controller: {e}")
    traceback.print_exc()
    sys.exit(1)


class AppController:
    """
    Classe principal que gerencia o ciclo de vida e o fluxo da aplicação.
    """
    def __init__(self, config: ConfigLoader) -> None:
        self.config: ConfigLoader = config
        self.logged_in_user: str | None = None
        self.user_permissions: List[str] = []
        try:
            self.authenticator: AuthManager = AuthManager(
                self.config.db_path,
                self.config.admin_user
            )
        except Exception as e:
            sg.popup_error(f"Erro ao inicializar o AuthManager:\n{e}", title="Erro de Autenticação")
            traceback.print_exc()
            sys.exit(1)


    def run(self) -> None:
        """Inicia o loop principal da aplicação (Login -> Menu)."""
        if not self.config or not self.authenticator:
            sg.popup_error("Falha na inicialização do controller (config ou auth). Encerrando.")
            return
        try:
            while True:
                login_win = LoginWindow(self.config, self.authenticator)
                username, permissions = login_win.run()

                print(f"DEBUG: Login bem-sucedido. Usuário: '{username}', Permissões carregadas: {permissions}")

                if not username:
                    break

                self.logged_in_user = username
                self.user_permissions = permissions

                menu_win = MenuWindow(self.config, self.logged_in_user, self.user_permissions)
                wants_to_logout = menu_win.run(self)

                if not wants_to_logout:
                    break
            print("Aplicação encerrada.")
        except Exception as e:
            print(f"Erro inesperado no loop principal do AppController:")
            traceback.print_exc()
            sg.popup_error(f"Erro inesperado na aplicação:\n{e}", title="Erro Fatal")

    # <-- ALTERAÇÃO AQUI ---
    # A lógica de hide/unhide foi REMOVIDA daqui.
    # A MenuWindow agora é responsável por isso.
    def _launch_tool(self, tool_key: str) -> None:
        """
        Inicia a janela da ferramenta correspondente à key do botão clicado no menu.
        Verifica as permissões antes de abrir a janela.
        """
        print(f"[DEBUG] _launch_tool chamada com tool_key: {tool_key}")

        if not self.logged_in_user or not self.config:
            sg.popup_error("Erro de autenticação ou configuração.", title="Erro")
            print("[ERROR] _launch_tool: Usuário não logado ou config ausente.")
            return

        print(f"[DEBUG] Tentando iniciar ferramenta: {tool_key} com permissões: {self.user_permissions}")

        try:
            if tool_key == '-ANALISADOR-':
                if 'run_analysis' in self.user_permissions:
                    print("[DEBUG] Abrindo AnalyzerWindow...")
                    analyzer = AnalyzerWindow(self.config, self.logged_in_user, self.user_permissions)
                    analyzer.run()
                    print("[DEBUG] AnalyzerWindow fechada.")
                else:
                    sg.popup_notify("Você não tem permissão para acessar esta ferramenta.", title="Acesso Negado")

            elif tool_key == '-ANALISADOR_INDUSTRIAS-':
                if 'run_analysis_industrias' in self.user_permissions:
                    print("[DEBUG] Abrindo AnalyzerIndustriasWindow...")
                    analyzer_ind = analyzer_industrias_window.AnalyzerIndustriasWindow(
                        self.config, self.logged_in_user, self.user_permissions
                    )
                    analyzer_ind.run()
                    print("[DEBUG] AnalyzerIndustriasWindow fechada.")
                else:
                    sg.popup_notify("Você não tem permissão para acessar esta ferramenta.", title="Acesso Negado")

            elif tool_key == '-AUTOMA_LHS-':
                if 'run_automation_lhs' in self.user_permissions:
                    print("[DEBUG] Abrindo AutomacaoWindow...")
                    automacao = automacao_window.AutomacaoWindow(self.config, self.logged_in_user)
                    automacao.run()
                    print("[DEBUG] AutomacaoWindow fechada.")
                else:
                    sg.popup_notify("Você não tem permissão para acessar esta ferramenta.", title="Acesso Negado")

            elif tool_key == '-FILTRO_SPED-':
                if 'run_filtro_sped' in self.user_permissions:
                    print("[DEBUG] Abrindo SpedFilterWindow...")
                    sped_filter = sped_filter_window.SpedFilterWindow(
                        self.config, self.logged_in_user
                    )
                    sped_filter.run()
                    print("[DEBUG] SpedFilterWindow fechada.")
                else:
                    sg.popup_notify("Você não tem permissão para acessar esta ferramenta.", title="Acesso Negado")

            elif tool_key == '-ADMIN_MENU-':
                if 'manage_users' in self.user_permissions or 'view_logs' in self.user_permissions:
                    print("[DEBUG] Abrindo AdminMenuWindow...")
                    admin_menu = AdminMenuWindow(self.config, self.logged_in_user)
                    admin_menu.run()
                    print("[DEBUG] AdminMenuWindow fechada.")
                else:
                    sg.popup_notify("Você não tem permissão para acessar o painel admin.", title="Acesso Negado")

            else:
                if tool_key != '-ADMIN_EMPRESAS-':
                    sg.popup_no_wait(f"Ferramenta '{tool_key}' não reconhecida ou em desenvolvimento.",
                                    title="Aviso", background_color=sg.theme_background_color(), text_color=sg.theme_text_color())

        except Exception as e:
            print(f"Erro CRÍTICO ao iniciar ou rodar a ferramenta {tool_key}:")
            traceback.print_exc()
            sg.popup_error(f"Ocorreu um erro CRÍTICO ao tentar abrir ou rodar a ferramenta '{tool_key}':\n\n{e}\n\nConsulte o terminal para mais detalhes.", title="Erro da Ferramenta")