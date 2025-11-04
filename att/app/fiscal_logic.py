import logging
import time
import os
import xml.etree.ElementTree as ET
import pandas as pd
import numpy as np
import FreeSimpleGUI as sg
from pathlib import Path
from typing import List, Tuple, Any, Dict, Optional

df_itens_global: Optional[pd.DataFrame] = None

class MultilineHandler(logging.Handler):
    """Handler do Logging para enviar logs para um elemento Multiline do PySimpleGUI."""
    def __init__(self, multiline_element: sg.Multiline):
        super().__init__()
        self.multiline = multiline_element

    def emit(self, record: logging.LogRecord) -> None:
        """Formata e envia o registro de log para o elemento Multiline."""
        msg = self.format(record)
        try:
            if self.multiline and self.multiline.Widget:
                self.multiline.update(f'{msg}\n', append=True, text_color_for_value='white')
        except Exception as e:
            print(f"Error updating GUI log: {e}")
            pass

def setup_logging(base_path: Path, multiline_element: Optional[sg.Multiline] = None, username: Optional[str] = None) -> Optional[Path]:
    logs_dir: Path = base_path / 'Logs_Analisador'
    log_filename_path: Optional[Path] = None
    try:
        logs_dir.mkdir(parents=True, exist_ok=True)
        timestamp = time.strftime("%Y-%m-%d_%H-%M-%S")
        log_filename = f'analise_{username or "unknown"}_{timestamp}.log'
        log_filename_path = logs_dir / log_filename
    except OSError as e:
        sg.popup_error(f"Não foi possível criar a pasta de logs.\nVerifique as permissões da pasta.\nCaminho: {logs_dir}\nErro: {e}", title="Erro de Log")
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    if logger.hasHandlers(): logger.handlers.clear()
    if log_filename_path:
        try:
            file_handler = logging.FileHandler(log_filename_path, encoding='utf-8')
            file_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
            file_handler.setFormatter(file_formatter)
            logger.addHandler(file_handler)
        except IOError as e:
            sg.popup_error(f"Não foi possível escrever no arquivo de log: {e}", title="Erro de Log")
            log_filename_path = None
    if multiline_element:
        multiline_handler = MultilineHandler(multiline_element)
        multiline_formatter = logging.Formatter('[%(asctime)s] %(message)s', '%H:%M:%S')
        multiline_handler.setFormatter(multiline_formatter)
        logger.addHandler(multiline_handler)
    if username: logging.info(f"Usuário '{username}' iniciou a sessão no programa.")
    return log_filename_path

def extrair_dados_sped(caminho_arquivo_sped: Path) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Lê o arquivo SPED e extrai dados dos registros C100 (cabeçalho) e C170 (itens).
    Usa o N_ITEM (Campo 2) do C170 como chave.
    
    Retorna:
        Tuple[pd.DataFrame, pd.DataFrame]: (df_sped_header, df_sped_itens)
    """
    logging.info('Lendo e processando arquivo SPED (C100 e C170)...')
    dados_completos = [] # Para os C100 (Cabeçalhos)
    dados_itens_sped = [] # Para os C170 (Itens)
    
    current_invoice_data: Dict[str, Any] = {}
    current_cfops: set[str] = set()
    current_chv: str = ''
    
    try:
        # Tenta latin-1 primeiro
        encoding_to_try = 'latin-1'
        try:
            f = open(caminho_arquivo_sped, 'r', encoding=encoding_to_try)
            for linha in f:
                campos = linha.strip().split('|')
                reg_type = campos[1] if len(campos) > 1 else None
                
                if reg_type == 'C100':
                    if current_invoice_data:
                        current_invoice_data['CFOP_SPED'] = '/'.join(sorted(list(current_cfops))) if current_cfops else ''
                        dados_completos.append(current_invoice_data)
                    current_cfops = set(); current_chv = ''
                    if len(campos) > 27:
                        current_invoice_data = {
                            'CHV_NFE': campos[9], 'VL_DOC_SPED': campos[12], 
                            'ICMS_SPED': campos[22], 'ICMS_ST_SPED': campos[23], 
                            'IPI_SPED': campos[25], 'PIS_SPED': campos[26], 'COFINS_SPED': campos[27], 
                            'FCP_ST_SPED': '0,00', 'IPI_DEVOL_SPED': '0,00', 
                            'ICMS_SN_SPED': '0,00', 'ICMS_MONO_SPED': '0,00'
                        }
                        current_chv = campos[9] 
                    else: current_invoice_data = {}
                        
                elif reg_type == 'C170' and current_invoice_data and current_chv:
                    if len(campos) > 11 and campos[11]: current_cfops.add(campos[11])
                    if len(campos) > 11:
                        dados_itens_sped.append({
                            'CHV_NFE': current_chv, 'N_ITEM_SPED': campos[2], 
                            'COD_PROD_SPED': campos[3], 'CFOP_SPED_ITEM': campos[11] 
                        })
            f.close()
        except UnicodeDecodeError:
            logging.warning(f"Falha ao ler SPED com {encoding_to_try}. Tentando utf-8...")
            encoding_to_try = 'utf-8'
            with open(caminho_arquivo_sped, 'r', encoding=encoding_to_try) as f:
                # Repete a lógica de leitura
                for linha in f:
                    campos = linha.strip().split('|')
                    reg_type = campos[1] if len(campos) > 1 else None
                    if reg_type == 'C100':
                        if current_invoice_data:
                            current_invoice_data['CFOP_SPED'] = '/'.join(sorted(list(current_cfops))) if current_cfops else ''
                            dados_completos.append(current_invoice_data)
                        current_cfops = set(); current_chv = ''
                        if len(campos) > 27:
                            current_invoice_data = {
                                'CHV_NFE': campos[9], 'VL_DOC_SPED': campos[12], 
                                'ICMS_SPED': campos[22], 'ICMS_ST_SPED': campos[23], 
                                'IPI_SPED': campos[25], 'PIS_SPED': campos[26], 'COFINS_SPED': campos[27], 
                                'FCP_ST_SPED': '0,00', 'IPI_DEVOL_SPED': '0,00', 
                                'ICMS_SN_SPED': '0,00', 'ICMS_MONO_SPED': '0,00'
                            }
                            current_chv = campos[9] 
                        else: current_invoice_data = {}
                    elif reg_type == 'C170' and current_invoice_data and current_chv:
                        if len(campos) > 11 and campos[11]: current_cfops.add(campos[11])
                        if len(campos) > 11:
                            dados_itens_sped.append({
                                'CHV_NFE': current_chv, 'N_ITEM_SPED': campos[2], 
                                'COD_PROD_SPED': campos[3], 'CFOP_SPED_ITEM': campos[11] 
                            })
                            
    except Exception as e: raise Exception(f"Erro inesperado ao ler o arquivo SPED ({encoding_to_try}): {e}")
    
    if current_invoice_data:
        current_invoice_data['CFOP_SPED'] = '/'.join(sorted(list(current_cfops))) if current_cfops else ''
        dados_completos.append(current_invoice_data)

    if not dados_completos: raise Exception("Nenhum registro C100 válido foi encontrado no SPED.")

    df_sped = pd.DataFrame(dados_completos)
    for col in ['VL_DOC_SPED', 'ICMS_SPED', 'ICMS_ST_SPED', 'IPI_SPED', 'PIS_SPED', 'COFINS_SPED', 'IPI_DEVOL_SPED', 'FCP_ST_SPED', 'ICMS_SN_SPED', 'ICMS_MONO_SPED']:
        if col in df_sped.columns: 
            df_sped[col] = pd.to_numeric(df_sped[col].astype(str).str.replace(',', '.'), errors='coerce').fillna(0).round(2)
        else:
            df_sped[col] = 0.0 
    df_sped = df_sped.fillna('')
    if 'CHV_NFE' in df_sped.columns: df_sped.drop_duplicates(subset=['CHV_NFE'], keep='first', inplace=True)

    df_sped_itens = pd.DataFrame(dados_itens_sped)
    if not df_sped_itens.empty:
        df_sped_itens = df_sped_itens.fillna('')
        df_sped_itens.drop_duplicates(subset=['CHV_NFE', 'N_ITEM_SPED'], keep='first', inplace=True)
        logging.info(f"Encontrados {len(df_sped_itens)} registros de itens (C170) no SPED.")
    else:
        df_sped_itens = pd.DataFrame(columns=['CHV_NFE', 'N_ITEM_SPED', 'COD_PROD_SPED', 'CFOP_SPED_ITEM'])
        logging.warning("Nenhum registro de item (C170) foi processado no SPED.")
        
    return df_sped, df_sped_itens 

def processar_pasta_xml(pasta_xmls: Path, window: sg.Window) -> pd.DataFrame:
    logging.info('Lendo arquivos XML...')
    dados_totais: List[Dict[str, Any]] = []
    dados_itens: List[Dict[str, Any]] = []
    ns = {'nfe': 'http://www.portalfiscal.inf.br/nfe'}

    def get_text(element: Optional[ET.Element], path: str, default: str = '') -> str:
        if element is None: return default
        node = element.find(path, ns)
        return node.text.strip() if node is not None and node.text is not None else default 

    def get_float(element: Optional[ET.Element], path: str, default: float = 0.0) -> float:
        text_val = get_text(element, path, '') # Usa get_text já com strip
        if not text_val: return default
        try:
            return float(text_val.replace(',', '.')) 
        except (ValueError, TypeError):
            return default

    try:
        lista_arquivos_xml = list(pasta_xmls.glob('*.xml')) + list(pasta_xmls.glob('*.XML'))
    except FileNotFoundError: raise Exception(f"A pasta de XMLs não foi encontrada: {pasta_xmls}")
    
    total_files = len(lista_arquivos_xml)
    logging.info(f"Encontrados {total_files} arquivos .xml/.XML para processar.")
    window.write_event_value('-PROGRESS_UPDATE-', (0, total_files))
    if not lista_arquivos_xml: raise Exception(f"Nenhum arquivo .xml ou .XML encontrado na pasta '{pasta_xmls}'.")

    chaves_processadas: set[str] = set()
    arquivos_com_erro = 0 # Contador de erros

    for i, arquivo in enumerate(lista_arquivos_xml):
        try:
            tree = ET.parse(str(arquivo))
            root = tree.getroot()
            inf_nfe = root.find('.//nfe:infNFe', ns)
            if inf_nfe is None:
                logging.warning(f"Tag <infNFe> não encontrada: {arquivo.name}. Pulando.")
                arquivos_com_erro += 1
                continue
            
            chave_nfe = inf_nfe.attrib.get('Id', '').replace('NFe', '')
            if not chave_nfe or len(chave_nfe) != 44: # Verifica chave
                logging.warning(f"Chave NFe inválida/ausente no XML: {arquivo.name}. Chave='{chave_nfe}'. Pulando.")
                arquivos_com_erro += 1
                continue

            if chave_nfe in chaves_processadas:
                logging.warning(f"XML DUPLICADO (mesma chave): {arquivo.name}. Pulando.")
                window.write_event_value('-PROGRESS_UPDATE-', (i + 1, total_files)) 
                continue
            chaves_processadas.add(chave_nfe)
            
            ide = inf_nfe.find('nfe:ide', ns)
            emit = inf_nfe.find('nfe:emit', ns) # Adicionado para pegar CNPJ/CPF
            numero_nf = get_text(ide, 'nfe:nNF')
            cnpj_emitente = get_text(emit, 'nfe:CNPJ', default=get_text(emit, 'nfe:CPF')) # Adicionado
            
            icms_tot_element = root.find('.//nfe:ICMSTot', ns)
            dados_impostos: Dict[str, float] = {
                'VL_DOC_XML': round(get_float(icms_tot_element, 'nfe:vNF'), 2),
                'ICMS_XML': round(get_float(icms_tot_element, 'nfe:vICMS'), 2),
                'ICMS_ST_XML': round(get_float(icms_tot_element, 'nfe:vST'), 2),
                'IPI_XML': round(get_float(icms_tot_element, 'nfe:vIPI'), 2),
                'IPI_DEVOL_XML': round(get_float(icms_tot_element, 'nfe:vIPIDevol'), 2),
                'FCP_ST_XML': round(get_float(icms_tot_element, 'nfe:vFCPST'), 2),
                'ICMS_SN_XML': 0.0,
                'ICMS_MONO_XML': 0.0
            }
                
            cfops_set: set[str] = set()
            cest_set: set[str] = set() # <-- ADICIONADO
            icms_sn_total_itens: float = 0.0
            icms_mono_total_itens: float = 0.0
            
            itens_list = root.findall('.//nfe:det', ns)
            if not itens_list:
                logging.warning(f"Nenhum item (<det>) encontrado no XML: {chave_nfe}. Pulando itens.")

            for item in itens_list:
                prod = item.find('nfe:prod', ns)
                imposto = item.find('nfe:imposto', ns)
                if prod is None or imposto is None: continue # Pula item se faltar prod ou imposto

                cfop_text = get_text(prod, 'nfe:CFOP'); cfops_set.add(cfop_text)
                cest_code = get_text(prod, 'nfe:CEST'); cest_set.add(cest_code) # <-- ADICIONADO
                
                cst_icms_xml = ''; vlr_bc_icms_xml = 0.0; p_icms_xml = 0.0
                vlr_icms_sn_item = 0.0
                
                icms_element = imposto.find('nfe:ICMS', ns) # Busca <ICMS> dentro de <imposto>
                if icms_element is not None:
                    # Pega o primeiro filho direto de <ICMS> (ex: <ICMS00>, <ICMSSN101>)
                    icms_type_tag = next(iter(icms_element), None) 
                    if icms_type_tag is not None:
                        # Tenta pegar CST ou CSOSN
                        cst_icms_xml = get_text(icms_type_tag, 'nfe:CST', default=get_text(icms_type_tag, 'nfe:CSOSN'))
                        
                        vlr_bc_icms_xml = get_float(icms_type_tag, 'nfe:vBC') 
                        p_icms_xml_raw = get_float(icms_type_tag, 'nfe:pICMS')
                        
                        if p_icms_xml_raw > 0: p_icms_xml = round(p_icms_xml_raw / 100.0, 4)
                        
                        vlr_icms_sn_item = get_float(icms_type_tag, 'nfe:vCredICMSSN')
                
                icms_sn_total_itens += vlr_icms_sn_item
                
                # --- INÍCIO DA MODIFICAÇÃO (ICMS MONOFÁSICO CORREÇÃO) ---
                # Soma todas as tags possíveis de ICMS Monofásico a nível de item
                vlr_icms_mono_item = 0.0
                vlr_icms_mono_item += get_float(imposto.find('.//nfe:vICMSMono', ns), '.')
                vlr_icms_mono_item += get_float(imposto.find('.//nfe:vICMSMonoOp', ns), '.')
                vlr_icms_mono_item += get_float(imposto.find('.//nfe:vICMSMonoDifer', ns), '.')
                vlr_icms_mono_item += get_float(imposto.find('.//nfe:vICMSMonoRet', ns), '.')
                icms_mono_total_itens += vlr_icms_mono_item
                # --- FIM DA MODIFICAÇÃO (ICMS MONOFÁSICO CORREÇÃO) ---
                                
                # --- INÍCIO DO BLOCO DE CÁLCULO MODIFICADO (REGRAS 1, 2 e 3) ---
                
                # --- CORREÇÃO (Arredondamento): Ler valores raw (sem round) ---
                vlr_unit_base = get_float(prod, 'nfe:vUnCom'); quantidade = get_float(prod, 'nfe:qCom'); vlr_frete_item = get_float(prod, 'nfe:vFrete'); vlr_seguro_item = get_float(prod, 'nfe:vSeg'); vlr_desconto_item = get_float(prod, 'nfe:vDesc'); vlr_outras_desp = get_float(prod, 'nfe:vOutro')
                vlr_icms_item = get_float(imposto.find('.//nfe:vICMS', ns), '.'); vlr_icms_st_item = get_float(imposto.find('.//nfe:vICMSST', ns), '.'); vlr_fcp_st_item = get_float(imposto.find('.//nfe:vFCPST', ns), '.'); vlr_pis_item = get_float(imposto.find('.//nfe:vPIS', ns), '.'); vlr_cofins_item = get_float(imposto.find('.//nfe:vCOFINS', ns), '.')
                
                # --- INÍCIO DA MODIFICAÇÃO (REGRA 1: VLR_IPI + IPI_DEVOL_ITEM) ---
                vlr_ipi_item = get_float(imposto.find('.//nfe:vIPI', ns), '.')
                
                # <--- CORREÇÃO 1: Busca a partir do 'item' (que é o <det>), não do 'imposto'
                imposto_devol = item.find('nfe:impostoDevol', ns) 
                vlr_ipi_devolvido_item = 0.0
                if imposto_devol is not None:
                    # <--- CORREÇÃO 2: Usa o caminho correto 'nfe:IPI/nfe:vIPIDevol'
                    vlr_ipi_devolvido_item = get_float(imposto_devol, 'nfe:IPI/nfe:vIPIDevol')
                
                # Regra 1: VLR_IPI = VLR_IPI (item) + IPI Devolvido (item)
                vlr_ipi_item = vlr_ipi_item + vlr_ipi_devolvido_item
                # --- FIM DA MODIFICAÇÃO (REGRA 1) ---
                
                vlr_prod_base = get_float(prod, 'nfe:vProd') # <-- LINHA NOVA

                # Arredonda o valor total do produto APENAS no final do cálculo
                # (REGRA 2 já é aplicada aqui, pois vlr_ipi_item já foi atualizado)
                vlr_prod_calculado = round(vlr_prod_base + vlr_ipi_item + vlr_icms_st_item + vlr_fcp_st_item + vlr_frete_item + vlr_seguro_item - vlr_desconto_item + vlr_outras_desp, 2)
                
                # --- INÍCIO DA MODIFICAÇÃO (REGRA 3 - BC PIS/COFINS) ---
                
                # 1. Determina qual ICMS deve ser DEDUZIDO:
                #    Se o item for Monofásico, a legislação permite não deduzir o ICMS Monofásico da BC PIS/COFINS.
                
                icms_a_deduzir = 0.0
                
                if vlr_icms_mono_item == 0.0:
                    # Item NÃO é Monofásico (ou o ICMS Mono é zero), aplica a dedução normal do ICMS e ICMS-SN.
                    icms_a_deduzir = round(vlr_icms_item, 2) + round(vlr_icms_sn_item, 2)
                else:
                    # Item É Monofásico, a dedução do ICMS para BC PIS/COFINS é ZERO (a legislação permite a exclusão)
                    # Note: Se a sua regra interna for deduzir o ICMS Monofásico, mude esta linha para:
                    # icms_a_deduzir = round(vlr_icms_mono_item, 2)
                    pass # Deixa icms_a_deduzir = 0.0
                
                # Calcula a Base de PIS/COFINS a nível de item
                # Base PIS/COFINS = VLR_PROD - ICMS_DEDUZIR - IPI - ICMSST - FCPST
                bc_pis_cofins_item = round(
                    vlr_prod_calculado - 
                    icms_a_deduzir -     # <-- Deduz ICMS Apenas se NÃO for Monofásico (ou 0 se Monofásico)
                    round(vlr_icms_st_item, 2) - 
                    round(vlr_fcp_st_item, 2) - 
                    round(vlr_ipi_item, 2), # <-- MUDANÇA (Usa o novo VLR_IPI)
                2)
                # --- FIM DA MODIFICAÇÃO (REGRA 3) ---
                
                # --- FIM DO BLOCO DE CÁLCULO MODIFICADO ---


                item_data: Dict[str, Any] = {
                    'CHV_NFE': chave_nfe, 'CNPJ_EMITENTE': cnpj_emitente, 'N_ITEM': item.attrib.get('nItem', ''), 
                    'COD_PROD': get_text(prod, 'nfe:cProd'), 'DESC_PROD': get_text(prod, 'nfe:xProd'), 
                    'NCM': get_text(prod, 'nfe:NCM'), 
                    'CEST': cest_code, # <-- ADICIONADO
                    'cBenef': get_text(prod, 'nfe:cBenef'), 
                    'CFOP': cfop_text, 
                    # --- CORREÇÃO (Arredondamento): Salvar QTD e VLR_UNIT sem round ---
                    'QTD': quantidade, 
                    'UNID': get_text(prod, 'nfe:uCom'), 
                    'VLR_UNIT': vlr_unit_base, 
                    'VLR_PROD': vlr_prod_calculado, # Este é o valor final calculado e arredondado
                    
                    # --- INÍCIO DA MODIFICAÇÃO (REQUEST 5 - DESPESA_XML) ---
                    'DESPESA_XML': round(vlr_outras_desp, 2), # Adiciona vOutro (Despesas)
                    # --- FIM DA MODIFICAÇÃO (REQUEST 5) ---
                    
                    'VLR_ICMS': round(vlr_icms_item, 2), 
                    'VLR_ICMS_ST': round(vlr_icms_st_item, 2), 
                    'VLR_FCP_ST': round(vlr_fcp_st_item, 2), 
                    'VLR_IPI': round(vlr_ipi_item, 2), # <--- Salva o VLR_IPI já somado (Regra 1)
                    'VLR_PIS': round(vlr_pis_item, 2), 
                    'VLR_COFINS': round(vlr_cofins_item, 2), 
                    'VLR_ICMS_SN': round(vlr_icms_sn_item, 2),
                    'VLR_ICMS_MONO': round(vlr_icms_mono_item, 2), # <--- Salva o VLR_ICMS Monofásico do item
                    
                    'BC_PIS_COFINS_CALC': bc_pis_cofins_item if bc_pis_cofins_item > 0 else 0.0, # <-- (Salva a nova BC - Regra 3)
                    
                    'VLR_TOTAL_NF': dados_impostos['VL_DOC_XML'], # Já arredondado
                    'CST_ICMS_XML': cst_icms_xml, 
                    'VLR_BC_ICMS_XML': round(vlr_bc_icms_xml, 2), # Arredonda o valor raw lido
                    'pICMS_XML': p_icms_xml # pICMS_XML já é arredondado para 4 casas
                }
                dados_itens.append(item_data)
                
            # Atualiza os totais de SN e Mono com os valores somados dos itens
            dados_impostos['ICMS_SN_XML'] = round(icms_sn_total_itens, 2)
            dados_impostos['ICMS_MONO_XML'] = round(icms_mono_total_itens, 2)

            linha_completa: Dict[str, Any] = {
                'CHV_NFE': chave_nfe, 
                'NUM_NF': numero_nf, # Adicionado NUM_NF
                'CNPJ_EMITENTE': cnpj_emitente, # Adicionado CNPJ
                'CFOP_XML': '/'.join(sorted(list(filter(None, cfops_set)))) if cfops_set else '', # Junta CFOPs dos itens
                'CEST_XML': '/'.join(sorted(list(filter(None, cest_set)))) if cest_set else '', # <-- ADICIONADO
            }
            linha_completa.update(dados_impostos) # Adiciona todos os impostos (incluindo SN e Mono atualizados)
            dados_totais.append(linha_completa)
            
        except ET.ParseError: 
            logging.warning(f"Ignorando XML mal formatado: {arquivo.name}"); 
            window.write_event_value('-XML_PARSE_ERROR-', arquivo.name); 
            arquivos_com_erro += 1
            continue
        except Exception as e: 
            logging.error(f"Erro inesperado ao processar o XML {arquivo.name}: {e}"); 
            arquivos_com_erro += 1
            continue
        
        window.write_event_value('-PROGRESS_UPDATE-', (i + 1, total_files))

    if not dados_totais: raise Exception("Nenhum XML válido foi processado ou todos resultaram em erro.")
    if arquivos_com_erro > 0:
        logging.warning(f"{arquivos_com_erro} de {total_files} arquivos XML não puderam ser processados.")

    logging.info("Processamento de XMLs concluído. Criando DataFrames e removendo duplicatas...")
    df_totais = pd.DataFrame(dados_totais)
    df_itens = pd.DataFrame(dados_itens) 

    chaves_originais = df_totais.shape[0]
    df_totais.drop_duplicates(subset=['CHV_NFE'], keep='first', inplace=True)
    if df_totais.shape[0] < chaves_originais:
        logging.warning(f"Removidas {chaves_originais - df_totais.shape[0]} notas duplicadas (mesma CHV_NFE) dos totais.")

    itens_originais = df_itens.shape[0]
    df_itens.drop_duplicates(subset=['CHV_NFE', 'N_ITEM'], keep='first', inplace=True)
    if df_itens.shape[0] < itens_originais:
        logging.warning(f"Removidos {itens_originais - df_itens.shape[0]} itens duplicados (mesma CHV_NFE + N_ITEM).")
    
    global df_itens_global
    df_itens_global = df_itens 
    
    return df_totais 


def ler_regras_acumuladores(caminho_regras: Path) -> pd.DataFrame:
    # (Esta função permanece inalterada)
    logging.info('Lendo arquivo de regras de acumuladores...')
    try:
        dtype_map = {'CNPJ_CPF': str, 'CFOP': str, 'ACUMULADOR': str}
        # Verifica extensão (case-insensitive)
        suffix = caminho_regras.suffix.lower()
        if suffix == '.csv':
            # Tenta com separador automático primeiro
            try:
                df = pd.read_csv(caminho_regras, dtype=dtype_map, sep=None, engine='python', encoding='utf-8-sig')
                if len(df.columns) < 3: raise ValueError("Poucas colunas detectadas.")
            except Exception:
                logging.warning("Detecção automática falhou. Tentando ',' e utf-8...")
                try: # Tenta vírgula (comum no Brasil)
                    df = pd.read_csv(caminho_regras, dtype=dtype_map, sep=',', encoding='utf-8-sig')
                except Exception:
                    logging.warning("Falha com ','. Tentando ';' e latin-1...")
                    df = pd.read_csv(caminho_regras, dtype=dtype_map, sep=';', encoding='latin-1') # Fallback
        elif suffix in ['.xlsx', '.xls']:
            try: df = pd.read_excel(caminho_regras, sheet_name='CNPJ/CFOP (SPED)', dtype=dtype_map)
            except Exception: logging.warning("'CNPJ/CFOP (SPED)' sheet not found. Reading the first sheet."); df = pd.read_excel(caminho_regras, dtype=dtype_map)
        else: raise ValueError("Formato de arquivo de regras não suportado. Use .csv ou .xlsx/.xls")

        required_cols = ['CNPJ_CPF', 'CFOP', 'ACUMULADOR']
        df.columns = df.columns.str.strip() # Limpa nomes das colunas
        missing_cols = [col for col in required_cols if col not in df.columns]
        if missing_cols: raise ValueError(f"O arquivo de regras não contém as colunas obrigatórias: {', '.join(missing_cols)}. Colunas encontradas: {df.columns.tolist()}")
        
        for col in required_cols: df[col] = df[col].astype(str).str.strip() # Garante string e remove espaços
        
        # Normaliza CNPJ/CPF (remove pontuação)
        def _normalize_cnpj_cpf(text: str) -> str:
            if not isinstance(text, str): return ''
            return ''.join(filter(str.isdigit, text))
        df['CNPJ_CPF'] = df['CNPJ_CPF'].apply(_normalize_cnpj_cpf)
            
        df.dropna(subset=required_cols, inplace=True) # Remove linhas onde a normalização falhou
        
        # Trata ACUMULADOR para remover ".0"
        df['ACUMULADOR'] = df['ACUMULADOR'].apply(
            lambda x: str(int(float(x))) if isinstance(x, str) and x.replace('.', '', 1).isdigit() and float(x) == int(float(x)) else str(x)
        )
        df['ACUMULADOR'] = df['ACUMULADOR'].str.replace(r'\.0$', '', regex=True)

        duplicates = df.duplicated(subset=['CNPJ_CPF', 'CFOP'], keep=False)
        if duplicates.any():
            logging.warning("Regras duplicadas (mesmo CNPJ_CPF e CFOP) encontradas. Marcando como 'REVISAR'.")
            df.loc[duplicates, 'ACUMULADOR'] = 'REVISAR'
        df.drop_duplicates(subset=['CNPJ_CPF', 'CFOP'], keep='first', inplace=True)
        
        logging.info(f"Encontradas {len(df)} regras de acumuladores únicas.")
        return df
    except FileNotFoundError: raise Exception(f"Arquivo de regras não encontrado em: {caminho_regras}")
    except ImportError: sg.popup_error("A biblioteca 'openpyxl' (para .xlsx) ou 'xlrd' (para .xls) é necessária.\n\nInstale com:\npip install openpyxl xlrd", title="Dependência Faltando"); raise
    except Exception as e: logging.error(f"Erro ao processar o arquivo de regras: {e}"); raise

def check_cfop_status(row: pd.Series) -> str:
    # (Esta função permanece inalterada)
    xml_cfops_str, sped_cfops_str = str(row.get('CFOP_XML', '')), str(row.get('CFOP_SPED', ''))
    xml_cfops = set(filter(None, xml_cfops_str.split('/')))
    sped_cfops = set(filter(None, sped_cfops_str.split('/')))
    if not xml_cfops and not sped_cfops: return 'N/A'
    if not xml_cfops or not sped_cfops: return 'DIVERGENTE'
    if len(xml_cfops) == 1 and len(sped_cfops) == 1:
        xml_cfop = list(xml_cfops)[0]; sped_cfop = list(sped_cfops)[0]
        expected_sped_cfop = xml_cfop
        if xml_cfop.startswith('5'): expected_sped_cfop = '1' + xml_cfop[1:]
        elif xml_cfop.startswith('6'): expected_sped_cfop = '2' + xml_cfop[1:]
        elif xml_cfop.startswith('7'): expected_sped_cfop = '3' + xml_cfop[1:]
        return 'OK' if sped_cfop == expected_sped_cfop else 'DIVERGENTE'
    expected_sped_equivalents = set()
    for cfop in xml_cfops:
        if cfop.startswith('5'): expected_sped_equivalents.add('1' + cfop[1:])
        elif cfop.startswith('6'): expected_sped_equivalents.add('2' + cfop[1:])
        elif cfop.startswith('7'): expected_sped_equivalents.add('3' + cfop[1:])
        else: expected_sped_equivalents.add(cfop)
    if sped_cfops == expected_sped_equivalents: return 'OK (Múltiplos)'
    else: return 'REVISAR (Múltiplos)'


def calcular_status_geral(row: pd.Series) -> str:
    # (Esta função permanece inalterada)
    if row['SITUACAO_NOTA'] in ['FALTA XML', 'FALTA NO SPED']: return row['SITUACAO_NOTA']
    status_cols = [col for col in row.index if col.startswith('STATUS_')]
    all_status_values = row[status_cols].values
    if 'DIVERGENTE' in all_status_values: return 'DIVERGENTE'
    # Inclui 'REVISAR (Múltiplos)' na checagem
    if 'REVISAR' in all_status_values or 'REVISAR (Múltiplos)' in all_status_values or row['SITUACAO_NOTA'] == 'SEM CNPJ NO XML': return 'REVISAR'
    return 'OK'


def _executar_analise_detalhada_interna(df_itens_xml: pd.DataFrame, arquivo_excel_regras: Path) -> pd.DataFrame:
    # (Esta função permanece inalterada)
    logging.info(f"Iniciando cruzamento detalhado com: {arquivo_excel_regras.name}")
    df_regras_detalhadas: Optional[pd.DataFrame] = None
    try:
        if not arquivo_excel_regras.exists(): raise FileNotFoundError(f"Arquivo de regras detalhadas não encontrado: {arquivo_excel_regras}")
        try: df_regras_detalhadas = pd.read_excel(arquivo_excel_regras, sheet_name='Planilha1')
        except Exception: 
            try: df_regras_detalhadas = pd.read_excel(arquivo_excel_regras); logging.warning(f"'Planilha1' não encontrada. Lendo a primeira aba.")
            except Exception as e_inner: raise ValueError(f"Erro ao ler o arquivo de regras Excel: {e_inner}")
        if df_regras_detalhadas is None or df_regras_detalhadas.empty: raise ValueError("Arquivo de regras detalhadas vazio ou inválido.")
        logging.info(f"[DEBUG] Colunas originais lidas das regras: {df_regras_detalhadas.columns.tolist()}")
        df_regras_detalhadas.columns = df_regras_detalhadas.columns.str.strip()
        logging.info(f"[DEBUG] Colunas das regras após limpeza (.strip()): {df_regras_detalhadas.columns.tolist()}")
        if 'NCM' not in df_regras_detalhadas.columns: raise ValueError("Coluna 'NCM' não encontrada no arquivo de regras detalhadas.")
        df_itens_xml['NCM'] = df_itens_xml['NCM'].astype(str).str.strip() 
        df_regras_detalhadas['NCM'] = df_regras_detalhadas['NCM'].astype(str).str.strip() 
        if df_regras_detalhadas.duplicated(subset=['NCM']).any():
            logging.warning("NCMs duplicados encontrados nas regras. Mantendo apenas a primeira ocorrência.")
            df_regras_detalhadas.drop_duplicates(subset=['NCM'], keep='first', inplace=True)
        colunas_regras_para_usar = ['NCM', 'PRODUTO', 'ST', 'CST PIS/COFINS', 'MVA ORIGINAL']
        colunas_regras_existentes = [col for col in colunas_regras_para_usar if col in df_regras_detalhadas.columns]
        logging.info(f"[DEBUG] Colunas selecionadas das regras para o merge: {colunas_regras_existentes}")
        df_analise = pd.merge(df_itens_xml, df_regras_detalhadas[colunas_regras_existentes], on='NCM', how='left', suffixes=('_XML', '_REGRA'))
        logging.info(f"[DEBUG] Colunas no dataframe após o merge: {df_analise.columns.tolist()}")
        coluna_regras_pis_original = 'CST PIS/COFINS'
        if coluna_regras_pis_original in df_analise.columns:
            logging.info(f"Traduzindo a coluna '{coluna_regras_pis_original}'...")
            df_analise[coluna_regras_pis_original] = df_analise[coluna_regras_pis_original].astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
            conditions = [df_analise[coluna_regras_pis_original] == '4', df_analise[coluna_regras_pis_original] == '6', df_analise[coluna_regras_pis_original] == '-']
            choices = ['MONOFÁSICO', 'ALÍQUOTA 0', 'NORMAL']
            # Usa np.select e garante que o default seja 'NORMAL' para outros casos não vazios/NaN
            df_analise['REGIME_PIS_COFINS'] = np.select(conditions, choices, default='NORMAL')
            # Onde a coluna original era vazia ou NaN, define como N/A
            df_analise.loc[df_analise[coluna_regras_pis_original].isna() | (df_analise[coluna_regras_pis_original] == ''), 'REGIME_PIS_COFINS'] = 'N/A'
            df_analise['REGIME_PIS_COFINS'] = df_analise['REGIME_PIS_COFINS'].fillna('N/A') # Garante
        else:
            logging.warning(f"Coluna '{coluna_regras_pis_original}' não encontrada nas regras. Tradução PIS/COFINS ignorada."); df_analise['REGIME_PIS_COFINS'] = 'N/A'
        logging.info("Merge detalhado (PROCV por NCM) aplicado.")
        return df_analise
    except Exception as e:
        logging.error(f"Erro durante a análise detalhada interna: {e}")
        return df_itens_xml # Retorna original em caso de erro


def executar_analise_completa(
    caminho_sped: Path, pasta_xmls: Path, caminho_regras: Path, window: sg.Window, username: str,
    cfop_sem_credito_icms: List[str], cfop_sem_credito_ipi: List[str], tolerancia_valor: float,
    caminho_regras_detalhadas: Optional[Path] = None 
) -> None:
    
    global df_itens_global
    try:
        logging.info(f"Análise iniciada pelo usuário: {username}.")
        
        df_sped, df_sped_itens = extrair_dados_sped(caminho_sped)
        df_xml = processar_pasta_xml(pasta_xmls, window) 
        df_regras = ler_regras_acumuladores(caminho_regras)
        regras_map = df_regras.set_index(['CNPJ_CPF', 'CFOP'])['ACUMULADOR'].to_dict()

        # Função get_acumulador permanece inalterada
        def get_acumulador(row: pd.Series, regras_map: Dict[Tuple[str, str], str]) -> str:
            cnpj_raw = row.get('CNPJ_EMITENTE', '')
            if not cnpj_raw or pd.isna(cnpj_raw): return ''
            # Normaliza CNPJ (remove pontuação)
            cnpj = ''.join(filter(str.isdigit, str(cnpj_raw)))
            if not cnpj: return ''
            
            cfops_str = str(row.get('CFOP_SPED', '')) if pd.notna(row.get('CFOP_SPED')) and row.get('CFOP_SPED') else str(row.get('CFOP_XML', ''))
            cfops = set(filter(None, cfops_str.split('/')))
            if not cfops: return ''
            
            found_acumuladores: set[str] = set()
            for cfop in cfops:
                acumulador = regras_map.get((cnpj, str(cfop))) # Usa CNPJ normalizado
                if acumulador: found_acumuladores.add(acumulador)
            
            if not found_acumuladores: return ''
            elif 'REVISAR' in found_acumuladores: return 'REVISAR'
            elif len(found_acumuladores) > 1:
                logging.warning(f"Múltiplos acumuladores ({found_acumuladores}) para CNPJ {cnpj}, CFOPs {cfops} na nota {row.get('CHV_NFE', '')}. Marcado REVISAR.")
                return 'REVISAR'
            else: return found_acumuladores.pop()

        logging.info('Cruzando dados SPED x XML (Cabeçalhos)...')
        df_recon = pd.merge(df_xml, df_sped, on='CHV_NFE', how='outer', indicator=True) # Usa indicator

        # Identifica origem e preenche NaNs
        df_recon['SITUACAO_NOTA'] = np.select(
            [df_recon['_merge'] == 'left_only', df_recon['_merge'] == 'right_only'],
            ['FALTA NO SPED', 'FALTA XML'],
            default='OK'
        )
        df_recon.drop(columns=['_merge'], inplace=True)

        numeric_cols = ['VL_DOC_XML', 'VL_DOC_SPED', 'ICMS_XML', 'ICMS_SPED', 'ICMS_ST_XML', 'ICMS_ST_SPED', 'FCP_ST_XML', 'FCP_ST_SPED', 'ICMS_SN_XML', 'ICMS_SN_SPED', 'ICMS_MONO_XML', 'ICMS_MONO_SPED', 'IPI_XML', 'IPI_SPED', 'IPI_DEVOL_XML', 'IPI_DEVOL_SPED', 'PIS_SPED', 'COFINS_SPED']
        string_cols = [ 'CHV_NFE', 'NUM_NF', 'CNPJ_EMITENTE', 'CFOP_XML', 'CFOP_SPED', 'CEST_XML' ] # <-- 'CEST_XML' ADICIONADO
        for col in numeric_cols:
            if col not in df_recon.columns: df_recon[col] = 0.0
        for col in string_cols:
             if col not in df_recon.columns: df_recon[col] = ''
        df_recon[numeric_cols] = df_recon[numeric_cols].fillna(0).round(2)
        df_recon[string_cols] = df_recon[string_cols].fillna('')
        
        # Marca SEM CNPJ apenas se a nota deveria estar OK
        df_recon.loc[(df_recon['SITUACAO_NOTA'] == 'OK') & (df_recon['CNPJ_EMITENTE'] == ''), 'SITUACAO_NOTA'] = 'SEM CNPJ NO XML'

        logging.info('Aplicando regras de acumuladores...')
        df_recon['ACUMULADOR'] = df_recon.apply(get_acumulador, axis=1, regras_map=regras_map)
        
        # Cálculos e Status (lógica permanece a mesma)
        df_recon['ICMS_TOTAL_XML'] = (df_recon['ICMS_XML'] + df_recon['ICMS_SN_XML']).round(2)
        df_recon['IPI_TOTAL_XML'] = (df_recon['IPI_XML'] + df_recon['IPI_DEVOL_XML']).round(2)

        # --- INÍCIO DA MODIFICAÇÃO (REQUEST 1 - IPI DEVOLUÇÃO) ---
        # Ajusta o IPI_SPED para bater com o IPI DEVOLVIDO em notas de devolução
        # onde o IPI_XML (vIPI) é zero, mas o IPI_DEVOL_XML é preenchido.
        logging.info("Ajustando IPI_SPED para notas de devolução (onde IPI_XML=0 e IPI_DEVOL_XML>0)...")
        condicao_devolucao_ipi = (
            (df_recon['IPI_XML'] == 0) & # vIPI (total) é 0
            (df_recon['IPI_DEVOL_XML'] > 0) & # vIPIDevol (total) é > 0
            (df_recon['IPI_TOTAL_XML'] == df_recon['IPI_DEVOL_XML']) # Garante que o IPI_TOTAL_XML é o de devolução
        )
        
        # Aplica a correção: IPI_SPED (que está errado) recebe o IPI_TOTAL_XML (que está correto)
        df_recon['IPI_SPED'] = np.where(
            condicao_devolucao_ipi,
            df_recon['IPI_TOTAL_XML'], # Força o SPED a ser 45.22 / 64.02 (o valor da devolução)
            df_recon['IPI_SPED']     # Mantém o valor original do SPED (C100) para outras notas
        )
        # --- FIM DA MODIFICAÇÃO (REQUEST 1 - IPI DEVOLUÇÃO) ---

        df_recon['STATUS_CFOP'] = df_recon.apply(check_cfop_status, axis=1) 
        impostos_a_verificar = ['ICMS', 'ICMS_ST', 'IPI', 'FCP_ST', 'ICMS_MONO']
        for imposto in impostos_a_verificar:
            sped_col, status_col = f'{imposto}_SPED', f'STATUS_{imposto}'; xml_col = f'{imposto}_XML'; xml_total_col = f'{imposto}_TOTAL_XML' if imposto in ['ICMS', 'IPI'] else xml_col
            # Garante colunas
            if sped_col not in df_recon.columns: df_recon[sped_col] = 0.0
            if xml_total_col not in df_recon.columns: df_recon[xml_total_col] = df_recon[xml_col] if xml_col in df_recon.columns else 0.0
            cond_cfop_sem_credito = pd.Series(False, index=df_recon.index)
            cfop_sped_col_exists = 'CFOP_SPED' in df_recon.columns # Verifica se a coluna existe
            if imposto == 'ICMS' and cfop_sem_credito_icms and cfop_sped_col_exists: 
                 cond_cfop_sem_credito = df_recon['CFOP_SPED'].apply(lambda x: isinstance(x, str) and any(cfop in x.split('/') for cfop in cfop_sem_credito_icms))
            elif imposto == 'IPI' and cfop_sem_credito_ipi and cfop_sped_col_exists: 
                 cond_cfop_sem_credito = df_recon['CFOP_SPED'].apply(lambda x: isinstance(x, str) and any(cfop in x.split('/') for cfop in cfop_sem_credito_ipi))
            cond_valores_iguais = (df_recon[xml_total_col] - df_recon[sped_col]).abs() <= tolerancia_valor
            df_recon[status_col] = np.where(cond_valores_iguais | cond_cfop_sem_credito, 'OK', 'DIVERGENTE')
        cond_valor_divergente = (df_recon['VL_DOC_XML'] - df_recon['VL_DOC_SPED']).abs() > tolerancia_valor
        df_recon['STATUS_VALOR'] = np.where(cond_valor_divergente & (df_recon['SITUACAO_NOTA'] == 'OK'), 'DIVERGENTE', 'OK')
        
        # --- INÍCIO DA MODIFICAÇÃO (REQUEST 4 - BC PIS/COFINS TOTAL) ---
        # Calcula o total da BC_PIS_COFINS somando os valores dos itens (calculados no XML)
        logging.info("Somando BC_PIS_COFINS_CALC dos itens para o total da nota...")
        if df_itens_global is not None and 'BC_PIS_COFINS_CALC' in df_itens_global.columns:
            df_itens_sum_bc = df_itens_global.groupby('CHV_NFE')['BC_PIS_COFINS_CALC'].sum().round(2).reset_index()
            df_recon = pd.merge(df_recon, df_itens_sum_bc, on='CHV_NFE', how='left')
            df_recon['BC_PIS_COFINS_CALC'] = df_recon['BC_PIS_COFINS_CALC'].fillna(0)
        else:
            logging.warning("df_itens_global ou BC_PIS_COFINS_CALC não encontrado. BC PIS/COFINS será 0.")
            df_recon['BC_PIS_COFINS_CALC'] = 0.0
        
        df_recon['BC_PIS_COFINS_CALC'] = df_recon['BC_PIS_COFINS_CALC'].apply(lambda x: max(x, 0))
        # --- FIM DA MODIFICAÇÃO (REQUEST 4) ---
        
        df_recon['PIS_CALC'] = (df_recon['BC_PIS_COFINS_CALC'] * 0.0165).round(2)
        df_recon['COFINS_CALC'] = (df_recon['BC_PIS_COFINS_CALC'] * 0.0760).round(2)
        df_recon['STATUS_PIS'] = np.where((df_recon['PIS_CALC'] - df_recon['PIS_SPED']).abs() <= tolerancia_valor, 'OK', 'DIVERGENTE')
        df_recon['STATUS_COFINS'] = np.where((df_recon['COFINS_CALC'] - df_recon['COFINS_SPED']).abs() <= tolerancia_valor, 'OK', 'DIVERGENTE')
        status_cols_to_na = [col for col in df_recon.columns if col.startswith('STATUS_')]
        df_recon.loc[df_recon['SITUACAO_NOTA'] != 'OK', status_cols_to_na] = 'N/A'
        df_recon['STATUS_GERAL'] = df_recon.apply(calcular_status_geral, axis=1)

        # --- PREPARAÇÃO DOS DADOS DOS ITENS (UNIFICADO) ---
        df_itens_final = df_itens_global.copy() if df_itens_global is not None else pd.DataFrame()

        def check_item_cfop(row: pd.Series) -> str:
            # (Função check_item_cfop permanece inalterada)
            xml_cfop = str(row.get('CFOP', '')) 
            sped_item_cfop = str(row.get('CFOP_SPED_ITEM', '')) 
            if sped_item_cfop == 'N/A no SPED' or not sped_item_cfop: return 'REVISAR (Sem SPED)'
            if not xml_cfop: return 'REVISAR (Sem XML)'
            expected_sped_cfop = xml_cfop
            if xml_cfop.startswith('5'): expected_sped_cfop = '1' + xml_cfop[1:]
            elif xml_cfop.startswith('6'): expected_sped_cfop = '2' + xml_cfop[1:]
            elif xml_cfop.startswith('7'): expected_sped_cfop = '3' + xml_cfop[1:]
            return 'OK' if sped_item_cfop == expected_sped_cfop else 'DIVERGENTE'

        if not df_itens_final.empty: 
            if not df_sped_itens.empty:
                logging.info("Cruzando itens XML x SPED (C170) usando N_ITEM...")
                df_itens_final = pd.merge(df_itens_final, df_sped_itens, 
                                          left_on=['CHV_NFE', 'N_ITEM'], 
                                          right_on=['CHV_NFE', 'N_ITEM_SPED'], 
                                          how='left')
                df_itens_final.drop(columns=['N_ITEM_SPED', 'COD_PROD_SPED'], inplace=True, errors='ignore')
                df_itens_final['CFOP_SPED_ITEM'] = df_itens_final['CFOP_SPED_ITEM'].fillna('N/A no SPED')
            else:
                logging.warning("Itens SPED (C170) não encontrados. CFOP do item ficará 'N/A'.")
                df_itens_final['CFOP_SPED_ITEM'] = 'N/A no SPED' 
            
            logging.info("Calculando status do CFOP a nível de item...")
            df_itens_final['STATUS_CFOP_ITEM'] = df_itens_final.apply(check_item_cfop, axis=1)
        
        if caminho_regras_detalhadas and not df_itens_final.empty:
            logging.info("Iniciando análise detalhada opcional (PROCV)...")
            try: df_itens_final = _executar_analise_detalhada_interna(df_itens_final, caminho_regras_detalhadas)
            except Exception as e: logging.warning(f"Falha na análise detalhada: {e}. Colunas das regras não adicionadas.")

        # --- Bloco de Merge e Prorateio (Início) ---
        if not df_itens_final.empty and not df_recon.empty: 
            # Lista das colunas do df_recon que queremos adicionar aos itens
            recon_cols_to_merge = [
                'CHV_NFE', 'NUM_NF', 'ACUMULADOR', 'SITUACAO_NOTA', 'STATUS_GERAL',
                'STATUS_VALOR', 'VL_DOC_XML', 'VL_DOC_SPED', # <-- VL_DOC_XML ADICIONADO
                'STATUS_CFOP', # Status do cabeçalho
                
                # Colunas de totais que serão prorrateadas
                'STATUS_ICMS', 'ICMS_SPED', 'ICMS_TOTAL_XML',
                'STATUS_ICMS_ST', 'ICMS_ST_SPED', 'ICMS_ST_XML',
                'STATUS_FCP_ST', 'FCP_ST_SPED', 'FCP_ST_XML',
                'STATUS_IPI', 'IPI_SPED', 'IPI_TOTAL_XML',
                'STATUS_ICMS_MONO', 'ICMS_MONO_SPED', 'ICMS_MONO_XML',
                #'BC_PIS_COFINS_CALC', # Esta é a BC TOTAL, a de item já está em df_itens_final
                'STATUS_PIS', 'PIS_CALC', 'PIS_SPED', 
                'STATUS_COFINS', 'COFINS_CALC', 'COFINS_SPED',
                
                'ICMS_SN_XML' # Mantido para cálculo VLR_ICMS_TOTAL_ITEM
            ]
            
            # Filtra a lista para incluir apenas colunas que REALMENTE existem em df_recon
            cols_existentes_em_recon = [col for col in recon_cols_to_merge if col in df_recon.columns]
            
            # Remove colunas que já existem em df_itens_final (exceto a chave) para evitar conflito no merge
            # IMPORTANTE: Mantém BC_PIS_COFINS_CALC, PIS_CALC, COFINS_CALC do df_itens_final (se existirem)
            cols_to_drop_from_itens = [
                col for col in cols_existentes_em_recon 
                if col in df_itens_final.columns and 
                col not in ['CHV_NFE', 'BC_PIS_COFINS_CALC', 'PIS_CALC', 'COFINS_CALC']
            ]
            if cols_to_drop_from_itens:
                df_itens_final = df_itens_final.drop(columns=cols_to_drop_from_itens)
            
            # Realiza o merge
            # Usamos suffixes para identificar colunas de PIS/COFINS (Total) vs (Item)
            df_itens_final = pd.merge(
                df_itens_final, 
                df_recon[cols_existentes_em_recon], 
                on='CHV_NFE', 
                how='left',
                suffixes=('_ITEM', '_TOTAL_NOTA') # Sufixo para PIS/COFINS/BC
            )
            
            # Renomeia colunas de PIS/COFINS após o merge
            # O PIS_CALC que veio do XML (nível item) fica PIS_CALC_ITEM
            # O PIS_CALC que veio do df_recon (nível nota) fica PIS_CALC_TOTAL_NOTA
            df_itens_final.rename(columns={
                'BC_PIS_COFINS_CALC_ITEM': 'BC_PIS_COFINS_CALC', # Mantém o nome padrão para a coluna do item
                'PIS_CALC_ITEM': 'PIS_CALC',
                'COFINS_CALC_ITEM': 'COFINS_CALC',
                'PIS_SPED_ITEM': 'PIS_SPED', # Renomeia o SPED (Total)
                'COFINS_SPED_ITEM': 'COFINS_SPED',
                
                # Guarda os totais da nota (que serão prorrateados) em colunas separadas
                'BC_PIS_COFINS_CALC_TOTAL_NOTA': 'BC_PIS_COFINS_CALC_TOTAL',
                'PIS_CALC_TOTAL_NOTA': 'PIS_CALC_TOTAL',
                'COFINS_CALC_TOTAL_NOTA': 'COFINS_CALC_TOTAL',
                'PIS_SPED_TOTAL_NOTA': 'PIS_SPED_TOTAL',
                'COFINS_SPED_TOTAL_NOTA': 'COFINS_SPED_TOTAL'
            }, inplace=True)


            # Preenche NaNs resultantes do merge (exceto a chave)
            cols_preencher = [col for col in cols_existentes_em_recon if col != 'CHV_NFE']
            # Adiciona as colunas renomeadas que vieram do merge
            cols_preencher.extend(['PIS_CALC_TOTAL', 'COFINS_CALC_TOTAL', 'PIS_SPED_TOTAL', 'COFINS_SPED_TOTAL'])

            for col in cols_preencher:
                if col in df_itens_final.columns: 
                    if pd.api.types.is_numeric_dtype(df_itens_final[col]):
                        df_itens_final[col] = df_itens_final[col].fillna(0)
                    else:
                        df_itens_final[col] = df_itens_final[col].fillna('')


            # --- INÍCIO DO Cálculo Proporcional de Impostos ---
            logging.info("Calculando impostos proporcionais a nível de item...")
            
            df_itens_final['VLR_PROD'] = pd.to_numeric(df_itens_final['VLR_PROD'], errors='coerce').fillna(0)
            df_itens_final['VL_DOC_XML'] = pd.to_numeric(df_itens_final['VL_DOC_XML'], errors='coerce').fillna(0)

            df_itens_final['TAXA_PROPORCAO_ITEM'] = np.where(
                df_itens_final['VL_DOC_XML'] > 0,
                df_itens_final['VLR_PROD'] / df_itens_final['VL_DOC_XML'],
                0 
            )
            
            # --- INÍCIO DAS MODIFICAÇÕES (Requests 1, 3, 4, 5 - Prorrateio) ---
            colunas_para_prorratear = [
                'ICMS_SPED', 
                # 'ICMS_TOTAL_XML', # <-- REMOVIDO (REQUEST 3 - ICMS do Item)
                'ICMS_ST_SPED', 'ICMS_ST_XML',
                'FCP_ST_SPED', 'FCP_ST_XML',
                # 'IPI_SPED', 'IPI_TOTAL_XML', # <-- REMOVIDO (REQUEST 1 - IPI Devolução)
                'ICMS_MONO_SPED', 'ICMS_MONO_XML',
                
                # 'PIS_SPED', 'PIS_CALC', # <-- REMOVIDO (REQUEST 5)
                # 'COFINS_SPED', 'COFINS_CALC' # <-- REMOVIDO (REQUEST 5)
                
                # Usa os totais que acabamos de renomear
                'PIS_SPED_TOTAL', 
                'COFINS_SPED_TOTAL'
            ]
            # --- FIM DAS MODIFICAÇÕES (Requests 1, 3, 4, 5) ---
            
            # 4. Aplica a taxa a cada coluna de imposto
            for col in colunas_para_prorratear:
                if col in df_itens_final.columns:
                    df_itens_final[col] = pd.to_numeric(df_itens_final[col], errors='coerce').fillna(0)
                    
                    # Renomeia o SPED Total Prorrateado para o nome final
                    novo_nome_col = col.replace('_TOTAL', '') # Ex: PIS_SPED_TOTAL vira PIS_SPED
                    
                    df_itens_final[novo_nome_col] = (df_itens_final[col] * df_itens_final['TAXA_PROPORCAO_ITEM']).round(2)
                    
                    # Remove a coluna total original se for diferente do novo nome
                    if novo_nome_col != col:
                        df_itens_final.drop(columns=[col], inplace=True, errors='ignore')
            
            # 5. Remove a coluna de taxa auxiliar
            df_itens_final.drop(columns=['TAXA_PROPORCAO_ITEM'], inplace=True, errors='ignore')
            
            # Remove PIS/COFINS CALC TOTAL (não são mais necessários)
            df_itens_final.drop(columns=['PIS_CALC_TOTAL', 'COFINS_CALC_TOTAL'], inplace=True, errors='ignore')


            # --- INÍCIO DA MODIFICAÇÃO (REQUEST 3 - ICMS Item) ---
            logging.info("Ajustando coluna 'ICMS_TOTAL_XML' (na aba Itens) para refletir o valor do item (VLR_ICMS)...")
            if 'ICMS_TOTAL_XML' in df_itens_final.columns and 'VLR_ICMS' in df_itens_final.columns:
                df_itens_final['ICMS_TOTAL_XML'] = df_itens_final['VLR_ICMS']
            # --- FIM DA MODIFICAÇÃO (REQUEST 3) ---
            
            # --- INÍCIO DA MODIFICAÇÃO (REQUEST 5 - PIS/COFINS por Item) ---
            # Recalcula PIS/COFINS CALC (do item) com base na BC (do item)
            logging.info("Recalculando PIS/COFINS com base na BC_PIS_COFINS do item...")
            if 'BC_PIS_COFINS_CALC' in df_itens_final.columns:
                df_itens_final['PIS_CALC'] = (df_itens_final['BC_PIS_COFINS_CALC'] * 0.0165).round(2)
                df_itens_final['COFINS_CALC'] = (df_itens_final['BC_PIS_COFINS_CALC'] * 0.0760).round(2)
            else:
                logging.warning("Coluna 'BC_PIS_COFINS_CALC' não encontrada em df_itens_final. PIS/COFINS Calc do item serão 0.")
                df_itens_final['PIS_CALC'] = 0.0
                df_itens_final['COFINS_CALC'] = 0.0
            # --- FIM DA MODIFICAÇÃO (REQUEST 5) ---

            logging.info("Cálculo proporcional de impostos concluído.")
            # --- FIM DO Cálculo Proporcional ---

            # Converte MVA para numérico (se existir)
            if 'MVA ORIGINAL' in df_itens_final.columns:
                df_itens_final['MVA ORIGINAL'] = pd.to_numeric(df_itens_final['MVA ORIGINAL'], errors='coerce').fillna(0)
            
            # --- INÍCIO DA MODIFICAÇÃO (REQUEST 2 - ICMS TOTAL ITEM) ---
            # Recalcula VLR_ICMS_TOTAL_ITEM para ser VLR_ICMS (do item) + VLR_ICMS_SN (do item) + VLR_ICMS_MONO (do item)
            if 'VLR_ICMS' in df_itens_final.columns and 'VLR_ICMS_SN' in df_itens_final.columns and 'VLR_ICMS_MONO' in df_itens_final.columns:
                df_itens_final['VLR_ICMS'] = pd.to_numeric(df_itens_final['VLR_ICMS'], errors='coerce').fillna(0)
                df_itens_final['VLR_ICMS_SN'] = pd.to_numeric(df_itens_final['VLR_ICMS_SN'], errors='coerce').fillna(0)
                df_itens_final['VLR_ICMS_MONO'] = pd.to_numeric(df_itens_final['VLR_ICMS_MONO'], errors='coerce').fillna(0)
                df_itens_final['VLR_ICMS_TOTAL_ITEM'] = (df_itens_final['VLR_ICMS'] + df_itens_final['VLR_ICMS_SN'] + df_itens_final['VLR_ICMS_MONO']).round(2)
            else:
                df_itens_final['VLR_ICMS_TOTAL_ITEM'] = df_itens_final['VLR_ICMS'] if 'VLR_ICMS' in df_itens_final.columns else 0.0
            # --- FIM DA MODIFICAÇÃO (REQUEST 2) ---

            # --- ALTERAÇÃO (Final - Resumo de Totais): Adiciona coluna de Diferença de Valor Total ---
            if 'VL_DOC_XML' in df_itens_final.columns and 'VL_DOC_SPED' in df_itens_final.columns:
                df_itens_final['DIF_VALOR_TOTAL'] = (df_itens_final['VL_DOC_XML'] - df_itens_final['VL_DOC_SPED']).round(2)
            else:
                df_itens_final['DIF_VALOR_TOTAL'] = 0.0
            # --- FIM DA ALTERAÇÃO ---
                
        # --- Bloco de Merge e Prorateio (Fim) ---

        # --- GERAÇÃO DO RELATÓRIO EXCEL ---
        caminho_saida = caminho_sped.parent / f'Relatorio_Conciliacao_Fiscal_{time.strftime("%Y%m%d_%H%M%S")}.xlsx' # Nome único
        logging.info(f"Gerando relatório em Excel: {caminho_saida}")
        try: writer = pd.ExcelWriter(str(caminho_saida), engine='xlsxwriter')
        except ImportError: sg.popup_error("'XlsxWriter' é necessário. Instale com: pip install XlsxWriter"); raise
        
        workbook = writer.book
        # Formatos (incluindo N/A)
        header_format = workbook.add_format({'bold': True, 'bg_color': '#2D3E50', 'font_color': '#FFFFFF', 'align': 'center', 'valign': 'vcenter', 'border': 1})
        currency_format = workbook.add_format({'num_format': 'R$ #,##0.00'})
        percent_format = workbook.add_format({'num_format': '0.00%'}) 
        
        # Formato 4 casas para QTD/VLR_UNIT
        number_format = workbook.add_format({'num_format': '#,##0.0000'}) 
        mva_format = workbook.add_format({'num_format': '0.00'}) # Formato 2 casas para MVA

        ok_format = workbook.add_format({'bg_color': '#C6EFCE', 'font_color': '#006100'})
        divergent_format_red = workbook.add_format({'bg_color': '#FFC7CE', 'font_color': '#9C0006'})
        revisar_format = workbook.add_format({'bg_color': '#FFEB9C', 'font_color': '#9C6500'})
        multiple_cfop_format = workbook.add_format({'bg_color': '#FFFF00', 'bold': True}) 
        na_format = workbook.add_format({'font_color': '#808080', 'italic': True}) # Formato para N/A


        # --- GERAÇÃO DA ABA 'Conciliacao' ---
        colunas_relatorio = [
            'STATUS_GERAL', 'SITUACAO_NOTA', 'CHV_NFE', 'NUM_NF', 'CNPJ_EMITENTE', 'ACUMULADOR', 
            'STATUS_VALOR', 'VL_DOC_XML', 'VL_DOC_SPED', 
            'STATUS_CFOP', 'CFOP_XML', 'CFOP_SPED', 
            'CEST_XML', # <-- ADICIONADO
            'STATUS_ICMS', 'ICMS_TOTAL_XML', 'ICMS_SPED', 
            'STATUS_ICMS_ST', 'ICMS_ST_XML', 'ICMS_ST_SPED', 
            'STATUS_FCP_ST', 'FCP_ST_XML', 'FCP_ST_SPED', 
            'STATUS_IPI', 'IPI_TOTAL_XML', 'IPI_SPED', 
            'STATUS_ICMS_MONO', 'ICMS_MONO_XML', 'ICMS_MONO_SPED', 
            'BC_PIS_COFINS_CALC', 'STATUS_PIS', 'PIS_CALC', 'PIS_SPED', 
            'STATUS_COFINS', 'COFINS_CALC', 'COFINS_SPED' 
        ] # Adicionado MONO
        df_recon_relatorio = df_recon[[col for col in colunas_relatorio if col in df_recon.columns]] 
        df_recon_relatorio.to_excel(writer, sheet_name='Conciliacao', index=False, startrow=1, header=False)
        worksheet_conciliacao = writer.sheets['Conciliacao']
        for col_num, value in enumerate(df_recon_relatorio.columns.values): worksheet_conciliacao.write(0, col_num, value, header_format)
        
        # Formatação Condicional Aba Conciliacao
        status_cols_conc = [col for col in df_recon_relatorio.columns if col.startswith('STATUS_')] + ['SITUACAO_NOTA']
        for col_name in status_cols_conc:
             try:
                 col_idx = df_recon_relatorio.columns.get_loc(col_name)
                 # Formatação padrão
                 worksheet_conciliacao.conditional_format(1, col_idx, len(df_recon_relatorio), col_idx, {'type': 'cell', 'criteria': '==', 'value': '"OK"', 'format': ok_format})
                 worksheet_conciliacao.conditional_format(1, col_idx, len(df_recon_relatorio), col_idx, {'type': 'cell', 'criteria': 'containing', 'value': 'REVISAR', 'format': revisar_format}) # Pega REVISAR e REVISAR (Múltiplos)
                 worksheet_conciliacao.conditional_format(1, col_idx, len(df_recon_relatorio), col_idx, {'type': 'cell', 'criteria': '==', 'value': '"DIVERGENTE"', 'format': divergent_format_red})
                 worksheet_conciliacao.conditional_format(1, col_idx, len(df_recon_relatorio), col_idx, {'type': 'cell', 'criteria': '==', 'value': '"FALTA XML"', 'format': divergent_format_red})
                 worksheet_conciliacao.conditional_format(1, col_idx, len(df_recon_relatorio), col_idx, {'type': 'cell', 'criteria': '==', 'value': '"FALTA NO SPED"', 'format': divergent_format_red})
                 worksheet_conciliacao.conditional_format(1, col_idx, len(df_recon_relatorio), col_idx, {'type': 'cell', 'criteria': '==', 'value': '"SEM CNPJ NO XML"', 'format': revisar_format})
                 # Formatação N/A
                 worksheet_conciliacao.conditional_format(1, col_idx, len(df_recon_relatorio), col_idx, {'type': 'cell', 'criteria': '==', 'value': '"N/A"', 'format': na_format})
             except KeyError: pass # Ignora se coluna não existir


        cfop_xml_idx = df_recon_relatorio.columns.get_loc('CFOP_XML') if 'CFOP_XML' in df_recon_relatorio.columns else -1
        cfop_sped_idx = df_recon_relatorio.columns.get_loc('CFOP_SPED') if 'CFOP_SPED' in df_recon_relatorio.columns else -1
        status_cfop_idx = df_recon_relatorio.columns.get_loc('STATUS_CFOP') if 'STATUS_CFOP' in df_recon_relatorio.columns else -1
        for index, row in df_recon_relatorio.iterrows():
            if cfop_xml_idx != -1 and '/' in str(row.get('CFOP_XML','')): worksheet_conciliacao.write(index + 1, cfop_xml_idx, row['CFOP_XML'], multiple_cfop_format)
            if cfop_sped_idx != -1 and '/' in str(row.get('CFOP_SPED','')): worksheet_conciliacao.write(index + 1, cfop_sped_idx, row['CFOP_SPED'], multiple_cfop_format)
            if status_cfop_idx != -1 and 'Múltiplos' in str(row.get('STATUS_CFOP','')): format_to_use = revisar_format if 'REVISAR' in str(row['STATUS_CFOP']) else multiple_cfop_format; worksheet_conciliacao.write(index + 1, status_cfop_idx, row['STATUS_CFOP'], format_to_use)
        
        # Ajuste de largura
        for i, col_name in enumerate(df_recon_relatorio.columns):
            if any(substring in col_name for substring in ['VL_', 'ICMS', 'IPI', 'PIS', 'COFINS', 'FCP', 'BC_']): worksheet_conciliacao.set_column(i, i, 18, currency_format)
            elif col_name == 'CHV_NFE': worksheet_conciliacao.set_column(i, i, 48)

            elif col_name == 'CEST_XML': worksheet_conciliacao.set_column(i, i, 25) # Largura fixa
            # --- FIM DA ALTERAÇÃO ---

            else: 
                try: max_len = max(len(str(col_name)), df_recon_relatorio[col_name].astype(str).map(len).max(), 8) + 2
                except: max_len = len(str(col_name)) + 5 # Fallback
                
                # Limita a largura máxima de qualquer outra coluna para 60
                worksheet_conciliacao.set_column(i, i, min(max_len, 60))
                
        worksheet_conciliacao.freeze_panes(1, 0); worksheet_conciliacao.autofilter(0, 0, len(df_recon_relatorio), len(df_recon_relatorio.columns)-1)


        # --- GERAÇÃO DA ABA 'Itens_XML' ---
        if not df_itens_final.empty:
            logging.info("Gerando aba 'Itens_XML' com detalhes da conciliação...")
            
            # --- INÍCIO DA MODIFICAÇÃO (REQUEST 5 - Colunas Itens) ---
            colunas_itens_xml = [
            # Status Geral (Primeira coluna)
            'STATUS_GERAL', 
            'SITUACAO_NOTA',

            # Identificação Item/Nota
            'CHV_NFE', 'NUM_NF', 'CNPJ_EMITENTE', 'ACUMULADOR', 'N_ITEM', 
            'COD_PROD', 'DESC_PROD', 'NCM', 
            'CEST', # <-- ADICIONADO

            # CFOPs e Status (a nível de item)
            'STATUS_CFOP_ITEM', 'CFOP', 'CFOP_SPED_ITEM',

            # Valores Totais (Cabeçalho)
            'STATUS_VALOR',     # <-- Este é o "Status" pedido
            'VL_DOC_XML',       # <-- Este é o "Valor Total XML" pedido
            'VL_DOC_SPED',      # <-- Este é o "Valor Total SPED" pedido
            'DIF_VALOR_TOTAL',  # <-- Este é o "Dif dos dois" pedido
            # --- FIM DA ALTERAÇÃO ---

            # Valores Item (XML)
            'cBenef', 
            'QTD', 'UNID', 'VLR_UNIT', # <-- QTD e VLR_UNIT agora são 4 casas
            'VLR_PROD',
            'DESPESA_XML', # <-- ADICIONADO (REQUEST 5)
            
            # 'VLR_ICMS' = ICMS do Item
            # 'VLR_ICMS_TOTAL_ITEM' = ICMS do Item + ICMS SN do Item
            'VLR_ICMS', 'VLR_ICMS_TOTAL_ITEM', 'VLR_BC_ICMS_XML', 'pICMS_XML', 
            'VLR_ICMS_ST', 'VLR_FCP_ST', 'VLR_IPI', 'VLR_PIS', 'VLR_COFINS', 
            'VLR_ICMS_MONO', # <--- ADICIONADO

            'BC_PIS_COFINS_CALC', # <-- REQUEST 4: BC do Item

            # Conciliação ICMS (Valores *Prorrateados* do Cabeçalho)
            'STATUS_ICMS', 'ICMS_TOTAL_XML', 'ICMS_SPED',

            # Conciliação ICMS-ST (Valores *Prorrateados* do Cabeçalho)
            'STATUS_ICMS_ST', 'ICMS_ST_XML', 'ICMS_ST_SPED', 

            # Conciliação FCP-ST (Valores *Prorrateados* do Cabeçalho)
            'STATUS_FCP_ST', 'FCP_ST_XML', 'FCP_ST_SPED', 

            # Conciliação IPI (Valores *Prorrateados* do Cabeçalho)
            'STATUS_IPI', 'IPI_TOTAL_XML', 'IPI_SPED',

            # Conciliação ICMS-MONO (Valores *Prorrateados* do Cabeçalho)
            'STATUS_ICMS_MONO', 'ICMS_MONO_XML', 'ICMS_MONO_SPED',
            
            # Conciliação PIS/COFINS (PIS/COFINS CALC = Item, PIS/COFINS SPED = Prorrateado)
            'STATUS_PIS', 'PIS_CALC', 'PIS_SPED', 
            'STATUS_COFINS', 'COFINS_CALC', 'COFINS_SPED',

            # Regras NCM (se existirem)
            'PRODUTO', 'ST', 'REGIME_PIS_COFINS', 'MVA ORIGINAL' 
            ]
            # --- FIM DAS MODIFICAÇÕES (Requests 2, 3, 4, 5) ---
            
            # Seleciona apenas as colunas que REALMENTE existem em df_itens_final
            colunas_itens_existentes = [col for col in colunas_itens_xml if col in df_itens_final.columns]
            df_itens_aba = df_itens_final[colunas_itens_existentes].copy()

            df_itens_aba.to_excel(writer, sheet_name='Itens_XML', index=False, startrow=1, header=False)
            worksheet_itens = writer.sheets['Itens_XML']
            for col_num, value in enumerate(df_itens_aba.columns.values):
                worksheet_itens.write(0, col_num, value, header_format)
            
            status_cols_itens = [col for col in df_itens_aba.columns if col.startswith('STATUS_')] + ['SITUACAO_NOTA']
            for col_name in status_cols_itens:
                 try:
                     col_idx = df_itens_aba.columns.get_loc(col_name)
                     # Formatação padrão
                     worksheet_itens.conditional_format(1, col_idx, len(df_itens_aba), col_idx, {'type': 'cell', 'criteria': '==', 'value': '"OK"', 'format': ok_format})
                     worksheet_itens.conditional_format(1, col_idx, len(df_itens_aba), col_idx, {'type': 'cell', 'criteria': 'containing', 'value': 'REVISAR', 'format': revisar_format})
                     worksheet_itens.conditional_format(1, col_idx, len(df_itens_aba), col_idx, {'type': 'cell', 'criteria': '==', 'value': '"DIVERGENTE"', 'format': divergent_format_red})
                     worksheet_itens.conditional_format(1, col_idx, len(df_itens_aba), col_idx, {'type': 'cell', 'criteria': '==', 'value': '"FALTA XML"', 'format': divergent_format_red})
                     worksheet_itens.conditional_format(1, col_idx, len(df_itens_aba), col_idx, {'type': 'cell', 'criteria': '==', 'value': '"FALTA NO SPED"', 'format': divergent_format_red})
                     worksheet_itens.conditional_format(1, col_idx, len(df_itens_aba), col_idx, {'type': 'cell', 'criteria': '==', 'value': '"SEM CNPJ NO XML"', 'format': revisar_format})
                     # Formatação N/A
                     worksheet_itens.conditional_format(1, col_idx, len(df_itens_aba), col_idx, {'type': 'cell', 'criteria': '==', 'value': '"N/A"', 'format': na_format})
                 except KeyError: pass # Ignora se coluna não existir (improvável aqui)

            for i, col_name in enumerate(df_itens_aba.columns):
                # Formatos de Valor (Moeda)
                
                # --- ALTERAÇÃO (Final - Resumo de Totais): Adicionado 'DIF_' e '_XML' (para DESPESA_XML)
                if any(substring in col_name for substring in ['VL_', '_SPED', '_CALC', '_XML', 'VLR_', 'DIF_']) and col_name not in ['CFOP_XML', 'CFOP_SPED', 'CFOP_SPED_ITEM', 'CST_ICMS_XML', 'VLR_UNIT']:
                     worksheet_itens.set_column(i, i, 16, currency_format)
                # Formatos Especiais
                elif col_name == 'pICMS_XML': worksheet_itens.set_column(i, i, 10, percent_format)
                elif col_name == 'MVA ORIGINAL': worksheet_itens.set_column(i, i, 12, mva_format) # Formato 2 casas
                elif col_name == 'QTD': worksheet_itens.set_column(i, i, 14, number_format) # Formato 4 casas
                elif col_name == 'VLR_UNIT': worksheet_itens.set_column(i, i, 14, number_format) # Formato 4 casas
                # Chave NFe
                elif col_name == 'CHV_NFE': worksheet_itens.set_column(i, i, 48)

                # --- ALTERAÇÃO (Largura CEST): Define largura fixa de 25 ---
                elif col_name == 'CEST': worksheet_itens.set_column(i, i, 25) # Largura fixa
                # Status e Situação (largura fixa menor)
                elif col_name.startswith('STATUS_') or col_name == 'SITUACAO_NOTA': worksheet_itens.set_column(i, i, 18)
                # Outros (largura automática)
                else:
                    try: max_len = max(len(str(col_name)), df_itens_aba[col_name].astype(str).map(len).max(), 8) + 2 
                    except: max_len = len(str(col_name)) + 5 # Fallback
                    width = min(max_len, 40) # Limita largura máxima
                    worksheet_itens.set_column(i, i, width)

            worksheet_itens.freeze_panes(1, 0)
            worksheet_itens.autofilter(0, 0, len(df_itens_aba), len(df_itens_aba.columns)-1)
        else:
             logging.warning("DataFrame de itens vazio. Aba 'Itens_XML' não será gerada.")

        # --- GERAÇÃO DA ABA 'Aliquota_XML' ---
        if not df_itens_final.empty and caminho_regras_detalhadas: # Só gera se usou regras NCM
            logging.info("Gerando aba 'Aliquota_XML'...")
            
            # --- INÍCIO DA MODIFICAÇÃO (REQUEST 2 - Aba Aliquota_XML) ---
            colunas_aliquota_xml = [
                'NUM_NF',           # <-- ADICIONADO
                'COD_PROD', 'DESC_PROD', 'NCM',
                'CEST', 
                'cBenef',           # <-- ADICIONADO
                'CFOP', 'CFOP_SPED_ITEM', 
                'VLR_TOTAL_NF', 'VLR_PROD',
                'CST_ICMS_XML', 'VLR_BC_ICMS_XML', 
                'VLR_ICMS',
                'VLR_ICMS_ST',      # <-- ADICIONADO
                'pICMS_XML'
                # Colunas de regras NCM serão adicionadas abaixo se existirem
            ]
            # --- FIM DA MODIFICAÇÃO (REQUEST 2) ---

            # Adiciona colunas de regras NCM apenas se elas existirem
            regras_ncm_cols = ['PRODUTO', 'ST', 'REGIME_PIS_COFINS', 'MVA ORIGINAL']
            for col in regras_ncm_cols:
                if col in df_itens_final.columns:
                    colunas_aliquota_xml.append(col)
            
            colunas_aliq_existentes = [col for col in colunas_aliquota_xml if col in df_itens_final.columns]
            df_aliquota_aba = df_itens_final[colunas_aliq_existentes].copy() 
            
            # --- INÍCIO DA MODIFICAÇÃO (REQUEST 3 - Rename) ---
            rename_map = { 
                'VLR_ICMS_TOTAL_ITEM': 'VLR_ICMS_SOMA_SN', # Renomeia a coluna de soma
                'VLR_ICMS': 'VLR_ICMS', # Mantém VLR_ICMS (do item)
                'pICMS_XML': 'Aliquota ICMS (XML)', 
                'PRODUTO': 'Produto (Regra)', 
                'REGIME_PIS_COFINS': 'Regime PIS/COFINS (Regra)', 
                'MVA ORIGINAL': 'MVA Original (Regra)' 
            }
            # --- FIM DA MODIFICAÇÃO (REQUEST 3 - Rename) ---

            actual_rename_map = {k: v for k, v in rename_map.items() if k in df_aliquota_aba.columns}
            df_aliquota_aba.rename(columns=actual_rename_map, inplace=True)
            
            # Remove duplicatas
            df_aliquota_aba.drop_duplicates(inplace=True)
            
            df_aliquota_aba.to_excel(writer, sheet_name='Aliquota_XML', index=False, startrow=1, header=False)
            worksheet_aliquota = writer.sheets['Aliquota_XML']
            
            # --- CORREÇÃO DE TYPO: df_aliqua_aba -> df_aliquota_aba ---
            for col_num, value in enumerate(df_aliquota_aba.columns.values): worksheet_aliquota.write(0, col_num, value, header_format)
            
            for i, col_name in enumerate(df_aliquota_aba.columns):
                if col_name == 'Aliquota ICMS (XML)': worksheet_aliquota.set_column(i, i, 18, percent_format)
                elif col_name == 'MVA Original (Regra)': worksheet_aliquota.set_column(i, i, 15, mva_format) # Formato 2 casas
                
                # --- INÍCIO DA MODIFICAÇÃO (REQUEST 2 - Formatação) ---
                elif col_name in ['VLR_BC_ICMS_XML', 'VLR_ICMS', 'VLR_ICMS_ST', 'VLR_PROD', 'VLR_TOTAL_NF']: 
                    worksheet_aliquota.set_column(i, i, 18, currency_format)
                # --- FIM DA MODIFICAÇÃO (REQUEST 2 - Formatação) ---

                elif col_name == 'CEST': worksheet_aliquota.set_column(i, i, 25) # Largura fixa

                else:
                    try: max_len = max(len(str(col_name)), df_aliquota_aba[col_name].astype(str).map(len).max(), 8) + 2 
                    except: max_len = len(str(col_name)) + 5
                    worksheet_aliquota.set_column(i, i, min(max_len, 40))
            worksheet_aliquota.freeze_panes(1, 0); worksheet_aliquota.autofilter(0, 0, len(df_aliquota_aba), len(df_aliquota_aba.columns)-1)
        elif not df_itens_final.empty:
             logging.info("Arquivo de regras detalhadas não fornecido. Aba 'Aliquota_XML' não será gerada.")

        if not df_recon.empty:
            logging.info("Gerando aba 'Resumo_Status'...")
            resumo_status = {}
            # Usa as colunas de status que *realmente* existem em df_recon
            colunas_status_resumo = [col for col in df_recon.columns if col.startswith('STATUS_')] + ['SITUACAO_NOTA']
            for col in colunas_status_resumo:
                if col in df_recon.columns: resumo_status[col] = df_recon[col].value_counts().to_dict()
            df_resumo = pd.DataFrame.from_dict(resumo_status, orient='index').fillna(0).astype(int)
            df_resumo.index.name = "Verificação"
            # Ordem preferencial das colunas
            status_cols_order = ['OK', 'DIVERGENTE', 'REVISAR', 'OK (Múltiplos)', 'REVISAR (Múltiplos)', 'N/A', 'FALTA XML', 'FALTA NO SPED', 'SEM CNPJ NO XML']
            # Inclui apenas colunas que existem no DataFrame
            cols_to_show = [col for col in status_cols_order if col in df_resumo.columns]
            df_resumo = df_resumo.reindex(columns=cols_to_show, fill_value=0) # Usa fill_value
            df_resumo.to_excel(writer, sheet_name='Resumo_Status', header=True)
            worksheet_resumo = writer.sheets['Resumo_Status']
            # Escreve cabeçalho formatado
            for col_num, value in enumerate(df_resumo.reset_index().columns.values): 
                worksheet_resumo.write(0, col_num, value, header_format)
            # Define larguras
            worksheet_resumo.set_column('A:A', 25) # Coluna "Verificação"
            worksheet_resumo.set_column(1, len(cols_to_show), 15) # Colunas de status
            worksheet_resumo.freeze_panes(1, 0)


        total_problemas = 0
        if 'STATUS_GERAL' in df_recon.columns:
            # Conta apenas os que não são 'OK' e nem 'N/A'
            total_problemas = df_recon['STATUS_GERAL'].apply(lambda x: isinstance(x, str) and x != 'OK' and x != 'N/A').sum()

        writer.close() 
        logging.info("Relatório Excel gerado com sucesso.")
        window.write_event_value('-THREAD_DONE-', (caminho_saida, total_problemas))

    except Exception as e:
        logging.exception("Ocorreu uma falha crítica na análise.")
        try:
            if 'writer' in locals() and writer is not None and hasattr(writer, 'close') and not writer.closed:
                writer.close()
        except Exception as close_e:
            logging.error(f"Erro ao tentar fechar o ExcelWriter após falha: {close_e}")
        window.write_event_value('-THREAD_ERROR-', f"{type(e).__name__}: {e}")