# att/app/automacao_logic.py
# (VERSÃO 24 - CORRETA)
# - IMPLEMENTADA A NAVEGAÇÃO MANUAL POR CLIQUES (v23)
# - Usa os seletores XPATH corretos das suas screenshots (<a> e não <span>).
# - Removido o driver.get(URL_CONSULTA_NFSE) da navegação.
# - Adicionada espera inteligente pela página de Emissão (em vez de time.sleep).
# - CORRIGIDO seletor de menu "Nota Fiscal" para ser EXATO (v24)

import logging
import time
import os
import shutil
import traceback
from pathlib import Path
from datetime import date
from typing import Tuple, List, Callable

# Importações do Selenium
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, StaleElementReferenceException
from selenium.webdriver.chrome.service import Service as ChromeService
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.common.action_chains import ActionChains 

# ==============================================================================
# --- CONSTANTES GLOBAIS ---
# ==============================================================================

URL_LOGIN = "https://notafiscal.linhares.es.gov.br/#/login"
URL_SELECAO_CONTRIBUINTE = "https://notafiscal.linhares.es.gov.br/#/selecaoEmpresa"
URL_EMISSAO_NFSE = "https://notafiscal.linhares.es.gov.br/#/emissaoNfse" # <-- Página intermediária
URL_CONSULTA_NFSE = "https://notafiscal.linhares.es.gov.br/#/consultaNfse" # <-- NOSSO DESTINO

TIMEOUT_PRINCIPAL = 25 
TIMEOUT_DOWNLOAD = 120
TIMEOUT_CURTO = 7 

# --- Localizadores (Página de Consulta) ---
LOC_CONSULTA_HEADER = (By.XPATH, "//*[contains(text(), 'Consulta e gerenciamento')]")
LOC_DATA_INI_INPUT = (By.XPATH, "//input[@placeholder='Data Inicial']")
LOC_DATA_FIM_INPUT = (By.XPATH, "//input[@placeholder='Data Final']")
LOC_PESQUISAR_BUTTON = (By.XPATH, "//button/span[text()='Pesquisar']")
LOC_LOADING_SPINNER = (By.CSS_SELECTOR, "span.loading-spinner")
LOC_SEM_RESULTADO = (By.XPATH, "//td[contains(text(), 'Nenhum resultado encontrado')]")

# --- Localizadores (Downloads) ---
LOC_IMPRIMIR_BUTTON = (By.XPATH, "//button[span[text()='Imprimir']]")
LOC_LIVRO_FISCAL_BUTTON = (By.XPATH, "//button[contains(., 'Livro Fiscal')]")
LOC_EXPORTAR_NF_BUTTON = (By.XPATH, "//button[span[text()='Exportar Notas Fiscais']]")

# --- Localizadores (Modal Exportar XML) ---
LOC_MODAL_DIALOG = (By.CSS_SELECTOR, "div.p-dialog-content")
LOC_MODAL_DATA_INI = (By.XPATH, "//div[@role='dialog']//input[@placeholder='Data Inicial*']")
LOC_MODAL_DATA_FIM = (By.XPATH, "//div[@role='dialog']//input[@placeholder='Data Final*']")
LOC_MODAL_DROPDOWN_SITUACAO = (By.XPATH, ".//div[contains(@class, 'p-dropdown')]")
LOC_MODAL_OPCAO_TODOS = (By.XPATH, "//li[@aria-label='Todos']")
LOC_MODAL_EXPORTAR_FINAL_BUTTON = (By.XPATH, "//div[contains(@class, 'p-dialog')]//button[contains(., 'Exportar Notas')]")


# ==============================================================================
# --- FUNÇÕES INTERNAS (Usadas pela função principal) ---
# ==============================================================================

def setup_driver(download_path: str) -> webdriver.Chrome:
    """Configura e inicia o driver do Chrome."""
    logging.info(">>> Configurando o driver do Chrome...")
    options = webdriver.ChromeOptions()
    prefs = {
        "download.default_directory": download_path,
        "download.prompt_for_download": False,
        "download.directory_upgrade": True,
        "plugins.always_open_pdf_externally": True
    }
    options.add_experimental_option("prefs", prefs)

    try:
        service = ChromeService(executable_path=ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)
    except Exception as e:
        logging.error(f"Falha ao instalar/iniciar o ChromeDriver: {e}")
        raise

    driver.maximize_window()
    logging.info(">>> Driver configurado!")
    return driver

def login(driver: webdriver.Chrome, wait: WebDriverWait, user: str, password: str) -> bool:
    """Executa o login no portal."""
    logging.info("1. Realizando login...")
    try:
        driver.get(URL_LOGIN)
        wait.until(EC.visibility_of_element_located((By.ID, "usuario"))).send_keys(user)
        
        logging.info("       - Digitindo senha...")
        pass_element = driver.find_element(By.ID, "senha")
        pass_element.click()
        pass_element.clear()
        
        for char in password:
            pass_element.send_keys(char)
            time.sleep(0.1) 
        
        logging.info("       - Senha digitada.")
        driver.find_element(By.XPATH, "//button[normalize-space()='Entrar']").click()

        failure_locator = (By.CLASS_NAME, "p-toast-message-content")  
        
        WebDriverWait(driver, TIMEOUT_PRINCIPAL).until(EC.any_of(
            EC.url_to_be(URL_SELECAO_CONTRIBUINTE),
            EC.visibility_of_element_located(failure_locator)
        ))

        if not driver.current_url.endswith(URL_SELECAO_CONTRIBUINTE):
            try:
                error_message = driver.find_element(*failure_locator).text
            except:
                error_message = "Erro de login desconhecido"
            logging.error(f"       - ERRO DE LOGIN: {error_message}")
            raise Exception(f"Login falhou: {error_message}")

        logging.info("       - Login realizado com sucesso!")
        return True
        
    except Exception as e:
        logging.error(f"       - ERRO CRÍTICO no login: {e}")
        driver.save_screenshot("ERRO_CRITICO_LOGIN.png")
        raise 

def selecionar_contribuinte(driver: webdriver.Chrome, wait: WebDriverWait, cnpj_numeros: str, cnpj_formatado: str) -> bool:
    """
    (MODIFICADO v23) Busca e seleciona o contribuinte E ESPERA a página
    de Emissão carregar (conforme image_8ebee4.png).
    """
    logging.info(f"2. Selecionando contribuinte: {cnpj_formatado}")

    if not driver.current_url.endswith(URL_SELECAO_CONTRIBUINTE):
        logging.info("     - Navegando de volta para a Seleção de Empresa...")
        driver.get(URL_SELECAO_CONTRIBUINTE)

    loader_locator = (By.CSS_SELECTOR, "div.p-datatable-loading-overlay")
    campo_busca_locator = (By.XPATH, "//input[@placeholder='Filtro']")
    
    campo_busca = None
    
    try:
        wait.until(EC.visibility_of_element_located((By.XPATH, "//div[contains(text(), 'Lista de Contribuintes')]")))

        logging.info("     - Localizando campo 'Filtro'...")
        campo_busca = wait.until(EC.element_to_be_clickable(campo_busca_locator))
        
        campo_busca.clear()
        campo_busca.send_keys(cnpj_formatado)
        logging.info(f"     - CNPJ {cnpj_formatado} digitado.")
        
        logging.info("     - Enviando tecla 'ENTER' para iniciar o filtro...")
        campo_busca.send_keys(Keys.ENTER)
        logging.info("     - Filtro (com ENTER) enviado.")

        try:
            WebDriverWait(driver, TIMEOUT_CURTO).until(EC.visibility_of_element_located(loader_locator))
            logging.info("     - Loader detectado. Aguardando filtro finalizar...")
        except TimeoutException:
            logging.warning("     - Aviso: Loader não foi detectado (filtro pode ter sido instantâneo).")
        
        wait.until(EC.invisibility_of_element_located(loader_locator))
        logging.info("     - Filtro finalizado (loader desapareceu).")

        selecionar_button_xpath = f"//tr[.//td[contains(., '{cnpj_formatado}')]]//button[@title='Selecionar Contribuinte']"
        
        logging.info(f"     - Procurando botão 'Selecionar' para {cnpj_formatado} (Timeout: {TIMEOUT_CURTO}s)...")
    
        try:
            button_wait = WebDriverWait(driver, TIMEOUT_CURTO) 
            
            # Espera o botão estar clicável
            botao_selecionar = button_wait.until(EC.element_to_be_clickable((By.XPATH, selecionar_button_xpath)))
            
            logging.info("     - Botão encontrado. Clicando (Método ActionChains)...")
            ActionChains(driver).move_to_element(botao_selecionar).click().perform()

            logging.info("     - Comando de clique enviado. Aguardando página de Emissão carregar...")
            
            # [--- MUDANÇA (v23): ESPERAR A PÁGINA DE EMISSÃO CARREGAR ---]
            # Em vez de esperar 5s, vamos esperar a URL de Emissão carregar.
            try:
                # Espera a URL mudar da 'selecaoEmpresa' para a 'emissaoNfse'
                wait.until(EC.url_contains("/emissaoNfse"))
                # Confirma se o header da página de emissão apareceu
                wait.until(EC.visibility_of_element_located((By.XPATH, "//h2[contains(text(), 'Emissão de Notas Fiscais')]")))
                logging.info("     - Página de Emissão carregada.")
            except TimeoutException:
                logging.warning("     - AVISO: A URL de Emissão (.../emissaoNfse) não carregou. A navegação pode falhar.")

            logging.info("     - Seleção concluída. Prosseguindo...")
            return True

        except TimeoutException:
            logging.warning(f"     - AVISO: Contribuinte {cnpj_formatado} não encontrado ou botão 'Selecionar' não está disponível/clicável. Pulando.")
            driver.save_screenshot(f"AVISO_SELECAO_FALHOU_{cnpj_numeros}.png")
            return False

    except TimeoutException:
        logging.error(f"     - ERRO: Timeout (etapa geral) ao tentar encontrar ou selecionar {cnpj_formatado}. PULANDO.")
        driver.save_screenshot(f"ERRO_TIMEOUT_SELECAO_{cnpj_numeros}.png")
        return False
    except Exception as e:
        logging.error(f"     - ERRO CRÍTICO ao tentar selecionar o CNPJ {cnpj_formatado}: {e}")
        logging.error(traceback.format_exc()) 
        driver.save_screenshot(f"ERRO_CRITICO_SELECAO_{cnpj_numeros}.png")
        return False

def _wait_for_download(download_path: str, pasta_destino: str, new_base_name: str, timeout: int) -> bool:
    """Espera por um download, renomeia e move."""
    logging.info(f"           - Monitorando downloads para '{new_base_name}'...")
    start_time = time.time()
    
    while time.time() - start_time < timeout:
        files = [f for f in os.listdir(download_path) if not f.endswith(('.crdownload', '.tmp'))]
        if files:
            latest_file_path = max([Path(download_path) / f for f in files], key=lambda p: p.stat().st_ctime)
            
            time.sleep(2) # Espera o Chrome liberar o arquivo
            
            try:
                extension = latest_file_path.suffix
                new_filename = f"{new_base_name}{extension}"
                destination_path = Path(pasta_destino) / new_filename

                destination_path.parent.mkdir(parents=True, exist_ok=True)
                
                shutil.move(str(latest_file_path), str(destination_path))
                logging.info(f"             - SUCESSO: Arquivo salvo como '{new_filename}'")
                return True
            except (IOError, OSError, Exception) as e:
                logging.warning(f"             - Aviso: Falha ao mover o arquivo (tentando novamente). Erro: {e}")
                time.sleep(3)
        
        time.sleep(1) 
    
    logging.error(f"             - ERRO: Timeout no download. Arquivo '{new_base_name}' não foi baixado.")
    return False

def _handle_alert_if_present(driver: WebDriver) -> bool:
    """Verifica e aceita um alerta."""
    try:
        WebDriverWait(driver, TIMEOUT_CURTO).until(EC.alert_is_present())
        alert = driver.switch_to.alert
        alert_text = alert.text
        logging.warning(f"--- ALERTA DO SITE ENCONTRADO ---\n{alert_text}\n---------------------------------")
        alert.accept()
        return True
    except TimeoutException:
        return False

def _force_click(driver: WebDriver, element: WebElement):
    """Executa um clique via JavaScript."""
    driver.execute_script("arguments[0].click();", element)
        

def _focus_and_type_date(driver: WebDriver, wait: WebDriverWait, locator: tuple, date_value_with_slashes: str):
    """Foca no campo via JS e digita os números da data."""
    logging.info(f"           - Tentando focar e digitar a data '{date_value_with_slashes}' no campo {locator}...")
    try:
        date_numbers = date_value_with_slashes.replace("/", "")
        
        if len(date_numbers) != 8:
            logging.warning(f"           - A data '{date_value_with_slashes}' não parece estar no formato DD/MM/YYYY. Tentando mesmo assim.")

        date_element = wait.until(EC.presence_of_element_located(locator))
        
        driver.execute_script("arguments[0].focus();", date_element)
        logging.info("           - Foco forçado via JavaScript.")
        
        date_element.send_keys(Keys.CONTROL, 'a')
        date_element.send_keys(Keys.DELETE)
        time.sleep(0.2)
        
        date_element.send_keys(date_numbers)
        logging.info(f"           - Números '{date_numbers}' digitados.")
        
        date_element.send_keys(Keys.TAB)
        logging.info(f"           - 'Tab' enviado.")
        
        time.sleep(0.3) 
        logging.info(f"           - Data '{date_value_with_slashes}' digitada com sucesso.")

    except Exception as e:
        logging.error(f"           - ERRO: Não foi possível focar e digitar a data no campo: {locator}")
        logging.error(traceback.format_exc())
        raise e

# --------------------------------------------------------------------------
# [--- MUDANÇA (v24): USANDO 'normalize-space()' PARA EXATIDÃO ---]
# --------------------------------------------------------------------------
def _navigate_to_consultation(driver: WebDriver, wait: WebDriverWait):
    """
    (MODIFICADO v24) Navega via cliques ("Nota Fiscal" -> "Consulta")
    usando um seletor exato (normalize-space) para evitar clicar
    em "Substituição Tributária" por engano.
    """
    logging.info("3. Navegando para Consulta (Método por Cliques v24)...")
    
    try:
        # 1. Clicar em "Nota Fiscal"
        # <a class="nav-link dropdown-toggle" ...>Nota Fiscal</a>
        
        # [--- MUDANÇA (v24): Troca de 'contains(text())' para 'normalize-space(.)' ---]
        # Isso garante que estamos clicando no link com o TEXTO EXATO "Nota Fiscal"
        xpath_nota_fiscal = "//a[contains(@class, 'nav-link') and normalize-space(.)='Nota Fiscal']"
        
        logging.info(f"     - Procurando menu EXATO: '{xpath_nota_fiscal}'")
        
        # Usar um wait de 10s
        menu_wait = WebDriverWait(driver, 10) 
        menu_nota_fiscal = menu_wait.until(EC.element_to_be_clickable((By.XPATH, xpath_nota_fiscal)))
        
        logging.info("     - Clicando em 'Nota Fiscal' (exato)...")
        menu_nota_fiscal.click()
        
        # 2. Esperar e Clicar em "Consulta" (baseado em image_8ec226.png)
        # <a class="dropdown-item" ... href="#/consultaNfse">Consulta</a>
        
        # Este seletor já está correto, pois o 'href' é específico
        xpath_consulta = "//a[contains(@class, 'dropdown-item') and @href='#/consultaNfse']"
        logging.info(f"     - Procurando submenu: '{xpath_consulta}'")
        
        submenu_consulta = menu_wait.until(EC.element_to_be_clickable((By.XPATH, xpath_consulta)))
        
        logging.info("     - Clicando em 'Consulta'...")
        submenu_consulta.click()

        # 3. Confirmar que chegamos na página de consulta
        logging.info("     - Aguardando carregamento da página de consulta...")
        wait.until(EC.url_contains(URL_CONSULTA_NFSE))
        wait.until(EC.visibility_of_element_located(LOC_CONSULTA_HEADER)) # Usando o seletor deste app
        logging.info("     - Navegação por cliques concluída com sucesso.")
        
    except Exception as e:
        logging.error(f"     - ERRO CRÍTICO: Falha ao navegar pelos cliques do menu ('{e.__class__.__name__}').")
        logging.error(f"     - Detalhe: {e}")
        driver.save_screenshot("ERRO_NAVEGACAO_CLIQUES.png")
        raise Exception("Falha ao navegar pelo menu. Verifique os seletores.") from e

# --------------------------------------------------------------------------
# [--- FIM DA MUDANÇA ---]
# --------------------------------------------------------------------------


def _fill_dates_and_search(driver: WebDriver, wait: WebDriverWait, data_inicial: str, data_final: str) -> bool:
    """Preenche as datas e pesquisa. Retorna False se não houver notas."""
    logging.info("4. Preenchendo o período...")
    wait.until(EC.visibility_of_element_located(LOC_CONSULTA_HEADER))
    
    _focus_and_type_date(driver, wait, LOC_DATA_INI_INPUT, data_inicial)
    _focus_and_type_date(driver, wait, LOC_DATA_FIM_INPUT, data_final)
    
    logging.info("           - Clicando em Pesquisar...")
    pesquisar_button = wait.until(EC.element_to_be_clickable(LOC_PESQUISAR_BUTTON))
    _force_click(driver, pesquisar_button) 

    logging.info("           - Aguardando a atualização da tabela de resultados...")
    
    try:
        WebDriverWait(driver, TIMEOUT_CURTO).until(EC.visibility_of_element_located(LOC_LOADING_SPINNER))
        logging.info("           - Animação de 'loading' detectada.")
    except TimeoutException:
        logging.warning("           - AVISO: Animação de 'loading' não foi detectada.")
        
    wait.until(EC.invisibility_of_element_located(LOC_LOADING_SPINNER))
    
    wait.until(EC.any_of(
        EC.presence_of_element_located((By.XPATH, "//td[contains(@class, 'p-element')]")), # <-- Seletor genérico para "qualquer" resultado
        EC.presence_of_element_located(LOC_SEM_RESULTADO)
    ))

    if driver.find_elements(*LOC_SEM_RESULTADO):
        logging.warning("           - AVISO: Nenhuma nota fiscal encontrada no período.")
        return False
    
    logging.info("           - Tabela de resultados atualizada. Notas encontradas.")
    return True

def _download_reports(driver: WebDriver, wait: WebDriverWait, 
                      temp_download_path: str, pasta_destino_cnpj: str, 
                      cnpj_numeros: str, data_inicial: str, data_final: str):
    """Executa os dois processos de download (PDF e XML)."""
    
    logging.info("5. Baixando o Livro Fiscal (PDF)...")
    
    imprimir_button = wait.until(EC.element_to_be_clickable(LOC_IMPRIMIR_BUTTON))
    _force_click(driver, imprimir_button)
    
    livro_fiscal_button = wait.until(EC.element_to_be_clickable(LOC_LIVRO_FISCAL_BUTTON))
    _force_click(driver, livro_fiscal_button)
    
    if not _handle_alert_if_present(driver):
        if not _wait_for_download(temp_download_path, pasta_destino_cnpj, f"{cnpj_numeros}_Livro_Fiscal", TIMEOUT_DOWNLOAD):
            logging.error("             - ERRO: Falha ao baixar o Livro Fiscal (PDF).")
    
    logging.info("6. Exportando as Notas Fiscais (XML)...")
    
    exportar_nf_button = wait.until(EC.element_to_be_clickable(LOC_EXPORTAR_NF_BUTTON))
    _force_click(driver, exportar_nf_button)
    
    modal_wait = WebDriverWait(driver, 10)
    modal_dialog = modal_wait.until(EC.visibility_of_element_located(LOC_MODAL_DIALOG))
    
    _focus_and_type_date(driver, modal_wait, LOC_MODAL_DATA_INI, data_inicial)
    _focus_and_type_date(driver, modal_wait, LOC_MODAL_DATA_FIM, data_final)

    logging.info("           - Selecionando a Situação 'Todos'...")
    situacao_dropdown = modal_dialog.find_element(*LOC_MODAL_DROPDOWN_SITUACAO)
    _force_click(driver, situacao_dropdown)
    
    todos_option = modal_wait.until(EC.element_to_be_clickable(LOC_MODAL_OPCAO_TODOS))
    _force_click(driver, todos_option)
    
    exportar_final_button = modal_wait.until(EC.element_to_be_clickable(LOC_MODAL_EXPORTAR_FINAL_BUTTON))
    _force_click(driver, exportar_final_button)
    
    if not _handle_alert_if_present(driver):
        if not _wait_for_download(temp_download_path, pasta_destino_cnpj, f"{cnpj_numeros}_XML_Notas", TIMEOUT_DOWNLOAD):
            logging.error("             - ERRO: Falha ao baixar os XMLs.")

    try:
        modal_dialog.find_element(By.XPATH, ".//button[span[text()='Fechar']]").click()
        wait.until(EC.invisibility_of_element_located(LOC_MODAL_DIALOG))
    except Exception:
        logging.warning("           - Aviso: Não foi possível fechar o modal de exportação.")


# ==============================================================================
# --- FUNÇÃO PRINCIPAL DO PROCESSO (CHAMADA PELA GUI) ---
# ==============================================================================

def processar_um_unico_cnpj_e_fechar(
    # NOTE: Esta função NÃO aceita 'window'. Ela usa 'logging' global.
    portal_user: str,
    portal_pass: str,
    start_date: date,
    end_date: date,
    cnpj_doc: str, # Recebe apenas UM CNPJ
    base_download_path: Path, # Pasta "Downloads_Automacao"
    progress_callback: Callable # Função para enviar updates para a GUI
):
    """
    Função principal que executa o "Loop Arcaico" para um único CNPJ.
    É chamada pela thread em 'automacao_window.py'.
    """
    
    logging.info("--- INICIANDO AUTOMAÇÃO WEB (MODO: UM POR UM) ---")
    progress_callback(0, 100, "Iniciando...") 

    start_date_str = start_date.strftime("%d/%m/%Y")
    end_date_str = end_date.strftime("%d/%m/%Y")
    
    cnpj_numeros = "".join(filter(str.isdigit, cnpj_doc))
    
    if len(cnpj_numeros) not in (11, 14):
         logging.error(f"CNPJ/CPF '{cnpj_doc}' é inválido.")
         raise ValueError(f"CNPJ/CPF '{cnpj_doc}' é inválido.")
         
    cnpj_formatado = cnpj_doc # Assume que já veio formatado da GUI
    prog_msg = f"({cnpj_formatado})"
    
    logging.info(f"\n--- Processando: {prog_msg} ---")
    
    pasta_destino_cnpj = base_download_path / cnpj_numeros
    
    progress_callback(10, 100, f"Processando: {prog_msg}") 
    pasta_destino_cnpj.mkdir(parents=True, exist_ok=True)
    
    driver: WebDriver | None = None 
    temp_download_path = None
    
    try:
        # 1. Abre o Navegador
        logging.info("1. Abrindo navegador...")
        # Cria pasta temp DENTRO da pasta de Downloads
        temp_download_path = base_download_path / "temp_downloads"
        if temp_download_path.exists():
            shutil.rmtree(temp_download_path)
        temp_download_path.mkdir(parents=True, exist_ok=True)
        
        driver = setup_driver(str(temp_download_path)) 
        wait = WebDriverWait(driver, TIMEOUT_PRINCIPAL)
        progress_callback(20, 100, "Navegador aberto")
        
        # 2. Login
        logging.info("2. Realizando login...")
        login(driver, wait, portal_user, portal_pass) 
        progress_callback(30, 100, "Login efetuado")
        
        # 3. Selecionar Contribuinte
        logging.info("3. Selecionando contribuinte...")
        success = selecionar_contribuinte(driver, wait, cnpj_numeros, cnpj_formatado) 
        
        if success:
            progress_callback(50, 100, "Contribuinte selecionado")
            
            # [--- PAUSA REMOVIDA DAQUI ---]
            # A espera agora é inteligente e acontece dentro da função 'selecionar_contribuinte'
            # e 'navigate_to_consultation'

            # 4. Navegar para Consulta (Agora usa a função de cliques v24)
            _navigate_to_consultation(driver, wait)
            progress_callback(60, 100, "Navegando para consulta")
            
            # 5. Preencher Datas e Pesquisar
            tem_notas = _fill_dates_and_search(driver, wait, start_date_str, end_date_str)
            
            if tem_notas:
                progress_callback(70, 100, "Notas encontradas. Baixando...")
                # 6. Baixar Documentos
                _download_reports(
                    driver, wait, 
                    str(temp_download_path), str(pasta_destino_cnpj), 
                    cnpj_numeros, 
                    start_date_str, end_date_str
                )
                progress_callback(90, 100, "Downloads concluídos")
            else:
                logging.info(f"Nenhuma nota encontrada para {prog_msg} no período.")
                progress_callback(90, 100, "Nenhuma nota encontrada")
        else:
            logging.warning(f"Não foi possível selecionar o contribuinte: {prog_msg}. Pulando.")
            # Esta é a linha que lança o erro da sua imagem
            raise Exception(f"Contribuinte {prog_msg} não encontrado ou falha na seleção.")
    
    except Exception as e_empresa:
        logging.error(f"Erro CRÍTICO ao processar a empresa {prog_msg}: {e_empresa}")
        logging.error(traceback.format_exc())
        if driver:
            driver.save_screenshot(f"ERRO_CRITICO_{cnpj_numeros}.png")
        raise e_empresa # Relança o erro para a GUI pegar
    
    finally:
        # 7. Fecha o Navegador
        if driver:
            try:
                driver.quit()
                logging.info(f"Navegador fechado para {prog_msg}.")
            except Exception as e_quit:
                logging.error(f"Erro ao fechar o navegador: {e_quit}")
        driver = None
        
        # Limpa pasta temp
        try:
            if temp_download_path and temp_download_path.exists():
                shutil.rmtree(temp_download_path)
                logging.info("Pasta temporária limpa.")
        except Exception as e:
            logging.error(f"Não foi possível limpar a pasta temporária: {e}")
    
    logging.info("--- PROCESSAMENTO DO CNPJ CONCLUÍDO ---")
    progress_callback(100, 100, "Processo finalizado")