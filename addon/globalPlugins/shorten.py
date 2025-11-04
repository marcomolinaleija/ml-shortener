# Complemento de NVDA: Acortador de Enlaces MarcoML con Historial
# Diálogo de historial con ListCtrl, cierre con ESC, y display de Identificador.

import threading
import time
import json
import os
import wx
import requests
import gui
import ui
import globalPluginHandler
import scriptHandler
import globalVars
import api # Módulo API de NVDA para copiar texto

# --- Configuración del Servicio y Archivos ---
SHORTENER_API_URL = "https://marco-ml.com/s/shorten/"
HEADERS = {"Content-Type": "application/json"}
HISTORY_FILE_PATH = os.path.join(globalVars.appArgs.configPath, "links_acortados.json")

# IDs para los botones del diálogo de historial
ID_COPY_SHORT = wx.NewIdRef()
ID_DELETE_ENTRY = wx.NewIdRef()
ID_CLOSE_HISTORY = wx.NewIdRef()

class ShortenerManager:
	"""Clase que maneja el historial de enlaces acortados (Persistencia)."""
	def __init__(self):
		self.history = []
		self.load_history()

	def _extract_identifier(self, short_url):
		"""Extrae el identificador del short_url (ej: 'rayoayplay')"""
		try:
			# Captura la parte después de /s/ (ej: 'rayoayplay/')
			path_segment = short_url.split('/s/')[-1].split('?')[0]
			# Elimina el slash si existe, para tener el identificador limpio
			identifier = path_segment.strip('/')
			return identifier if identifier else short_url
		except Exception:
			return short_url

	def load_history(self):
		"""Carga el historial de enlaces acortados desde el archivo JSON."""
		if os.path.exists(HISTORY_FILE_PATH):
			try:
				with open(HISTORY_FILE_PATH, 'r', encoding='utf-8') as file:
					self.history = json.load(file)
				
				# Fix para entradas antiguas que no tenían el campo 'identifier'
				for entry in self.history:
					if 'identifier' not in entry:
						entry['identifier'] = self._extract_identifier(entry.get('short_url', entry.get('short', 'N/A')))
						
			except Exception:
				print("ShortenerManager: El archivo de historial estaba corrupto o vacío. Iniciando nuevo historial.")
				self.history = []
		
	def save_history(self):
		"""Guarda el historial de enlaces acortados en el archivo JSON."""
		try:
			with open(HISTORY_FILE_PATH, 'w', encoding='utf-8') as file:
				json.dump(self.history, file, indent=4)
		except Exception as e:
			print(f"ShortenerManager: Error al guardar el historial: {e}")

	def add_to_history(self, original_url, short_url):
		"""Añade un enlace al historial y lo guarda, extrayendo el identificador corto."""
		
		new_entry = {
			"timestamp": time.strftime('%Y-%m-%d %H:%M:%S'),
			"original": original_url,
			"short_url": short_url,
			"identifier": self._extract_identifier(short_url)
		}
		self.history.insert(0, new_entry) # Añadir al principio
		self.save_history()

	def delete_entry(self, index):
		"""Elimina una entrada del historial por índice."""
		if 0 <= index < len(self.history):
			deleted_entry = self.history.pop(index)
			self.save_history()
			return deleted_entry
		return None

	def shorten_and_copy(self, url_original, nombre_custom=""):
		"""Lógica de la petición POST a la API, copia el resultado y guarda."""
		
		payload = {"original_url": url_original}
		if nombre_custom:
			payload["custom_name"] = nombre_custom
			
		ui.message("Mandando señal a la API...")
		
		try:
			response = requests.post(SHORTENER_API_URL, headers=HEADERS, data=json.dumps(payload))
			
			if response.status_code in [200, 201]:
				data = response.json()
				url_acortada = data.get("short_url") or data.get("shortened_url")

				if url_acortada:
					
					# 1. Copiar al portapapeles con la API de NVDA
					api.copyToClip(url_acortada)
					
					# 2. Guardar en el historial (esto llama al método que extrae el identificador)
					self.add_to_history(url_original, url_acortada)
					
					# 3. Notificar el éxito
					ui.message(f"✅ ¡Listo! URL acortada ({url_acortada}) y copiada al portapapeles. El diálogo sigue abierto.")
					
				else:
					ui.message(f"🚨 ¡Falla! El servidor no devolvió la URL acortada. Respuesta completa: {response.text}")

			elif response.status_code == 400:
				error_detail = response.text
				if "Custom name already exists" in error_detail:
					ui.message("❌ ¡Error! El nombre personalizado ya está ocupado. ¡Prueba con otro!")
				else:
					ui.message("❌ ¡Error del servidor (400)! Revisa los datos.")

			else:
				ui.message(f"🔥 ¡Falla del servidor! Código {response.status_code}.")

		except requests.exceptions.RequestException as e:
			ui.message("🔌 ¡No hay señal! Falló la conexión a la API. Checa tu internet.")
		except Exception as e:
			ui.message(f"🚨 Ocurrió un error inesperado al acortar: {str(e)}")

# Instancia global del manager
shortener_manager = ShortenerManager()


class ShortenerDialog(wx.Dialog):
	"""Diálogo para que el usuario ingrese la URL y el nombre personalizado (Persistente)."""
	def __init__(self, parent):
		super(ShortenerDialog, self).__init__(parent, title="Acortador MarcoML")
		self.panel = wx.Panel(self)
		self.create_interface()
		self.SetSize((450, 250))
		self.url_field.SetFocus()
		
		# Configuración para que ESC funcione
		accel_tbl = wx.AcceleratorTable([
			(wx.ACCEL_NORMAL, wx.WXK_ESCAPE, wx.ID_CANCEL)
		])
		self.SetAcceleratorTable(accel_tbl)

	def create_interface(self):
		sizer = wx.BoxSizer(wx.VERTICAL)
		
		url_label = wx.StaticText(self.panel, label="&URL Original:")
		sizer.Add(url_label, 0, wx.ALL | wx.EXPAND, 5)
		self.url_field = wx.TextCtrl(self.panel)
		sizer.Add(self.url_field, 0, wx.ALL | wx.EXPAND, 5)

		name_label = wx.StaticText(self.panel, label="&Nombre Personalizado (Opcional):")
		sizer.Add(name_label, 0, wx.ALL | wx.EXPAND, 5)
		self.name_field = wx.TextCtrl(self.panel)
		sizer.Add(self.name_field, 0, wx.ALL | wx.EXPAND, 5)
		
		btn_sizer = wx.StdDialogButtonSizer()
		
		ok_button = wx.Button(self.panel, wx.ID_OK, "Acortar URL")
		cancel_button = wx.Button(self.panel, wx.ID_CANCEL, "Cerrar")
		
		btn_sizer.AddButton(ok_button)
		btn_sizer.AddButton(cancel_button)
		btn_sizer.Realize()
		sizer.Add(btn_sizer, 0, wx.ALL | wx.CENTER, 5)

		self.panel.SetSizerAndFit(sizer)

		ok_button.Bind(wx.EVT_BUTTON, self.on_shorten_click)

	def on_shorten_click(self, event):
		"""Valida, lanza la petición en hilo y limpia campos (sin cerrar el diálogo)."""
		original_url = self.url_field.GetValue().strip()
		custom_name = self.name_field.GetValue().strip()

		if not original_url:
			wx.MessageBox("La URL original no puede estar vacía.", "Error", wx.ICON_ERROR)
			self.url_field.SetFocus()
			return

		# 1. Ejecutar la lógica de acortamiento en un hilo
		t = threading.Thread(
			target=shortener_manager.shorten_and_copy, 
			args=(original_url, custom_name), 
			daemon=True
		)
		t.start()
		
		# 2. Limpiar campos para la siguiente URL (mantener el diálogo abierto)
		self.url_field.Clear()
		self.name_field.Clear()
		self.url_field.SetFocus() # Volver a poner el foco en la URL


class HistoryDialog(wx.Dialog):
	"""Diálogo para mostrar el historial con ListCtrl y opciones de gestión."""
	def __init__(self, parent):
		super(HistoryDialog, self).__init__(parent, title="Historial MarcoML Shortener")
		self.panel = wx.Panel(self)
		self.create_interface()
		self.SetSize((600, 450))
		self.Center()
		
		# Fix: Usar AcceleratorTable para asegurar el cierre con ESC
		accel_tbl = wx.AcceleratorTable([
			(wx.ACCEL_NORMAL, wx.WXK_ESCAPE, wx.ID_CANCEL)
		])
		self.SetAcceleratorTable(accel_tbl)

	def create_interface(self):
		main_sizer = wx.BoxSizer(wx.VERTICAL)

		# ListCtrl para el historial
		self.history_list = wx.ListCtrl(
			self.panel, 
			style=wx.LC_REPORT | wx.LC_SINGLE_SEL | wx.LC_HRULES | wx.LC_VRULES
		)
		
		# Columnas del ListCtrl (Identificador como primera columna para el speech)
		self.history_list.InsertColumn(0, "Identificador/Nombre", width=150)
		self.history_list.InsertColumn(1, "URL Original", width=300)
		self.history_list.InsertColumn(2, "Fecha", width=150)
		
		self.load_history_data()

		main_sizer.Add(self.history_list, 1, wx.EXPAND | wx.ALL, 10)

		# Sizer para botones de acción y cierre
		action_sizer = wx.BoxSizer(wx.HORIZONTAL)
		
		copy_button = wx.Button(self.panel, ID_COPY_SHORT, "Copiar Enlace Acortado")
		delete_button = wx.Button(self.panel, ID_DELETE_ENTRY, "Eliminar Entrada")
		# El botón de cerrar ahora usa ID_CANCEL
		close_button = wx.Button(self.panel, wx.ID_CANCEL, "Cerrar (ESC)")

		action_sizer.Add(copy_button, 0, wx.ALL, 5)
		action_sizer.Add(delete_button, 0, wx.ALL, 5)
		action_sizer.AddStretchSpacer() 
		action_sizer.Add(close_button, 0, wx.ALL, 5)

		main_sizer.Add(action_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

		self.panel.SetSizer(main_sizer)
		
		# Bindings de eventos
		copy_button.Bind(wx.EVT_BUTTON, self.on_copy_short)
		delete_button.Bind(wx.EVT_BUTTON, self.on_delete_entry)
		# Doble click para copiar (Accesibilidad rápida)
		self.history_list.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self.on_copy_short)


	def load_history_data(self):
		"""Carga los datos del manager al ListCtrl."""
		self.history_list.DeleteAllItems()
		for index, entry in enumerate(shortener_manager.history):
			
			display_identifier = entry.get('identifier', 'N/A')
			
			# Lógica de corrección de display: Si la URL acortada original termina en '/' 
			# y el identificador no, lo agregamos para la visualización que quieres.
			if entry.get('short_url', '').endswith('/') and not display_identifier.endswith('/'):
				display_identifier += '/'

			# Columna 0: Identificador/Nombre (el valor principal que NVDA lee)
			self.history_list.InsertItem(index, display_identifier) 
			# Columna 1: URL Original
			self.history_list.SetItem(index, 1, entry['original'])
			# Columna 2: Fecha
			self.history_list.SetItem(index, 2, entry['timestamp'])

	def on_copy_short(self, event):
		"""Copia la URL acortada (completa) seleccionada al portapapeles."""
		selected_index = self.history_list.GetFirstSelected()
		if selected_index == -1:
			ui.message("Selecciona un enlace del historial primero.")
			return
		
		# Buscamos la URL COMPLETA en el manager para copiar, no solo el identificador de la columna.
		try:
			full_short_url = shortener_manager.history[selected_index]['short_url']
			api.copyToClip(full_short_url)
			ui.message(f"Copiado: {full_short_url}")
		except IndexError:
			ui.message("Error al obtener la URL completa.")


	def on_delete_entry(self, event):
		"""Elimina la entrada seleccionada del historial."""
		selected_index = self.history_list.GetFirstSelected()
		if selected_index == -1:
			ui.message("Selecciona un enlace del historial para eliminar.")
			return
		
		# Pedir confirmación (más accesible que un simple delete)
		confirm_dlg = wx.MessageDialog(
			self, 
			"¿Estás seguro de que quieres eliminar esta entrada del historial?", 
			"Confirmar Eliminación", 
			wx.YES_NO | wx.ICON_QUESTION
		)
		
		if confirm_dlg.ShowModal() == wx.ID_YES:
			deleted_entry = shortener_manager.delete_entry(selected_index)
			if deleted_entry:
				# Recargar los datos de la lista para reflejar el cambio
				self.load_history_data()
				ui.message(f"Enlace eliminado: {deleted_entry.get('identifier', 'entrada')}")
			else:
				ui.message("Error: No se pudo eliminar la entrada seleccionada.")
		
		confirm_dlg.Destroy()


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	
	def __init__(self):
		super(GlobalPlugin, self).__init__()
		self._shortener_dialog = None
		self.add_to_tools_menu()

	def add_to_tools_menu(self):
		"""Añade el submenú MarcoML Shortener al menú de herramientas."""
		
		toolsMenu = gui.mainFrame.sysTrayIcon.toolsMenu

		shortenerSubMenu = wx.Menu()

		addShortenerMenuItem = wx.MenuItem(shortenerSubMenu, wx.ID_ANY, "Acortar URL (&A)")
		viewHistoryMenuItem = wx.MenuItem(shortenerSubMenu, wx.ID_ANY, "Ver Historial (&H)")

		shortenerSubMenu.Append(addShortenerMenuItem)
		shortenerSubMenu.Append(viewHistoryMenuItem)

		toolsMenu.AppendSubMenu(shortenerSubMenu, "&MarcoML Shortener")

		gui.mainFrame.sysTrayIcon.Bind(wx.EVT_MENU, self.open_shortener_window, addShortenerMenuItem)
		gui.mainFrame.sysTrayIcon.Bind(wx.EVT_MENU, self.view_history, viewHistoryMenuItem)

	def open_shortener_window(self, event):
		"""Muestra el diálogo para acortar la URL."""
		wx.CallAfter(self.show_dialog_and_process)

	def show_dialog_and_process(self):
		"""Muestra el diálogo y maneja su persistencia."""
		frame = gui.mainFrame
		
		if self._shortener_dialog and self._shortener_dialog.IsShown():
			self._shortener_dialog.Raise()
			return
		
		dialog = ShortenerDialog(frame)
		self._shortener_dialog = dialog 
		
		dialog.ShowModal() 
		
		dialog.Destroy()
		self._shortener_dialog = None

	def view_history(self, event):
		"""Muestra el diálogo de historial con ListCtrl."""
		wx.CallAfter(self.show_history_dialog)

	def show_history_dialog(self):
		"""Abre el diálogo modal de historial."""
		if not shortener_manager.history:
			ui.message("El historial está vacío. ¡Acorta algo primero!")
			return

		dialog = HistoryDialog(gui.mainFrame)
		dialog.ShowModal()
		dialog.Destroy()


	# --- Scripts decorados ---

	@scriptHandler.script(
		description="Abre el diálogo para acortar una URL.",
		category="MarcoML Shortener",
		gesture=None 
	)
	def script_open_shortener_window(self, gesture):
		self.open_shortener_window(None)

	@scriptHandler.script(
		description="Muestra el historial de enlaces acortados.",
		category="MarcoML Shortener",
		gesture=None
	)
	def script_view_history(self, gesture):
		self.view_history(None)
