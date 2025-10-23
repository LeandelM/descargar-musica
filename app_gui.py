import customtkinter as ctk
import tkinter as tk
import threading

# Autenticación/licencia online
import auth_client
import licencia

# Ajustes persistentes (con fallback si no existe settings.py)
try:
    import settings as app_settings  # type: ignore
except Exception:  # fallback simple
    app_settings = None


def load_settings() -> dict:
    defaults = {"audio_quality": "192", "ffmpeg_threads": "2", "video_quality": "720p"}
    if not app_settings:
        return dict(defaults)
    try:
        return app_settings.load_settings()
    except Exception:
        return dict(defaults)


def save_settings(data: dict) -> None:
    if app_settings:
        try:
            app_settings.save_settings(data)
        except Exception:
            pass


ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class App(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Descargador de Música y Video")
        self.geometry("800x600")

        # Estado
        self.queue: list[dict] = []
        self._downloading = False
        self._progress_epoch = 0
        self._last_progress = 0.0
        self.settings = load_settings()

        # Encabezado
        self.label = ctk.CTkLabel(self, text="Descargador de Música y Video", font=("Arial", 24))
        self.label.pack(pady=16)

        # Entrada + opciones de formato
        entry = ctk.CTkFrame(self)
        entry.pack(pady=(0, 10))
        self.entry_url = ctk.CTkEntry(entry, width=520, placeholder_text="Pega aquí el enlace o playlist de YouTube")
        self.entry_url.grid(row=0, column=0, padx=(0, 8))
        self.btn_agregar = ctk.CTkButton(entry, text="Agregar", command=self.agregar_enlace)
        self.btn_agregar.grid(row=0, column=1)
        self.var_formato = tk.StringVar(value="MP3 (audio)")
        self.sel_formato = ctk.CTkOptionMenu(entry, values=["MP3 (audio)", "MP4 (video)"], variable=self.var_formato, width=140)
        self.sel_formato.grid(row=0, column=2, padx=(8, 0))

        # Lista (cola)
        list_frame = ctk.CTkFrame(self)
        list_frame.pack(padx=10, pady=8, fill="both", expand=True)
        self.listbox = tk.Listbox(list_frame, height=10, width=100)
        self.listbox.pack(side="left", fill="both", expand=True)
        scrollbar = tk.Scrollbar(list_frame)
        scrollbar.pack(side="right", fill="y")
        self.listbox.config(yscrollcommand=scrollbar.set)
        scrollbar.config(command=self.listbox.yview)
        self.listbox.bind('<Double-Button-1>', self._on_listbox_double_click)

        # Progreso
        self.progress = ctk.CTkProgressBar(self, width=720)
        self.progress.set(0)
        self.progress.pack(pady=(6, 0))
        self.progress_label = ctk.CTkLabel(self, text="Progreso: 0%")
        self.progress_label.pack(pady=(2, 8))

        # Acciones
        actions = ctk.CTkFrame(self)
        actions.pack(pady=(0, 10))
        self.btn_descargar_todo = ctk.CTkButton(actions, text="Descargar Todo", command=self.descargar_todo_bg)
        self.btn_descargar_todo.grid(row=0, column=0, padx=8)
        self.btn_limpiar = ctk.CTkButton(actions, text="Limpiar Lista", command=self.limpiar_lista)
        self.btn_limpiar.grid(row=0, column=1, padx=8)
        self.btn_eliminar = ctk.CTkButton(actions, text="Eliminar seleccionado", command=self.eliminar_seleccionado)
        self.btn_eliminar.grid(row=0, column=2, padx=8)
        self.btn_ajustes = ctk.CTkButton(actions, text="Ajustes", command=self.abrir_ajustes)
        self.btn_ajustes.grid(row=0, column=3, padx=8)

        # Log
        self.text_log = ctk.CTkTextbox(self, width=760, height=180)
        self.text_log.pack(pady=6)

        # Login primero
        self._set_controls(False)
        self.after(50, self._show_login_first)

    # Utilidades UI
    def _append_log(self, text: str):
        self.text_log.insert("end", text)
        self.text_log.see("end")

    @staticmethod
    def _sanitize_input_url(url: str) -> str:
        # Quitar espacios y comillas comunes cuando el usuario pega el enlace
        return (url or "").strip().strip("'\"“”‘’")

    def _reset_progress(self):
        self.progress.set(0)
        self.progress_label.configure(text="Progreso: 0%")

    def _set_controls(self, enabled: bool):
        state = "normal" if enabled else "disabled"
        for b in (self.btn_agregar, self.btn_limpiar, self.btn_descargar_todo, self.btn_eliminar, self.btn_ajustes):
            b.configure(state=state)

    # Login/licencia
    def _show_login_first(self):
        fp = licencia.get_machine_fingerprint()
        self._show_login_dialog(fp, initial_message="Inicie sesión para continuar")

    def _show_login_dialog(self, fingerprint: str, initial_message: str = ""):
        top = ctk.CTkToplevel(self)
        top.title("Iniciar sesión")
        top.geometry("460x320")
        top.grab_set()

        ctk.CTkLabel(top, text="Correo").pack(pady=(12, 2))
        e_user = ctk.CTkEntry(top, width=360)
        e_user.pack()
        ctk.CTkLabel(top, text="Contraseña").pack(pady=(12, 2))
        e_pass = ctk.CTkEntry(top, width=360, show="*")
        e_pass.pack()

        status = ctk.CTkLabel(top, text=initial_message or "")
        status.pack(pady=8)

        def do_login():
            email = e_user.get().strip()
            passwd = e_pass.get().strip()
            if not email or not passwd:
                status.configure(text="Ingrese usuario y contraseña")
                return

            def worker():
                ok, msg = auth_client.login(email, passwd)
                def after_login():
                    status.configure(text=msg)
                    if not ok:
                        btn_login.configure(state="normal")
                        return
                    ok2, msg2, exp = auth_client.check_license(fingerprint)
                    if not ok2:
                        ok2, msg2, exp = auth_client.activate_license(fingerprint)
                    if ok2:
                        status.configure(text=f"Licencia OK. Expira: {exp}")
                        top.destroy()
                        self._set_controls(True)
                    else:
                        status.configure(text=msg2)
                        btn_login.configure(state="normal")
                self.after(0, after_login)

            threading.Thread(target=worker, daemon=True).start()
            btn_login.configure(state="disabled")
            status.configure(text="Conectando…")

        btns = ctk.CTkFrame(top)
        btns.pack(pady=10)
        btn_login = ctk.CTkButton(btns, text="Iniciar sesión", command=do_login)
        btn_login.grid(row=0, column=0, padx=6)
        ctk.CTkButton(btns, text="Cerrar", command=top.destroy).grid(row=0, column=1, padx=6)

    # Acciones
    def agregar_enlace(self):
        url = self._sanitize_input_url(self.entry_url.get())
        if not url:
            self._append_log("[!] Ingresa un enlace válido.\n")
            return
        item = {"url": url, "title": "(cargando título...)", "status": "pendiente"}
        self.queue.append(item)
        self.listbox.insert("end", f"{item['title']} - {url}")
        self.entry_url.delete(0, "end")

        def fetch_title():
            title = None
            err = None
            try:
                import yt_dlp
                with yt_dlp.YoutubeDL({'quiet': True, 'noplaylist': False}) as ydl:
                    info = ydl.extract_info(url, download=False)
                    title = info.get('title')
            except Exception as e:
                err = str(e)
            def update():
                if title:
                    item["title"] = title
                    idx = self.queue.index(item)
                    self.listbox.delete(idx)
                    self.listbox.insert(idx, f"{title} - {url}")
                else:
                    self._append_log(f"[!] No se pudo obtener el título: {err or 'desconocido'}\n")
                self._append_log(f"[+] Agregado a la lista: {title or url}\n")
            self.after(0, update)

        threading.Thread(target=fetch_title, daemon=True).start()

    def limpiar_lista(self):
        self.queue.clear()
        self.listbox.delete(0, "end")
        self._reset_progress()
        self.text_log.delete("1.0", "end")

    def eliminar_seleccionado(self):
        sel = list(self.listbox.curselection())
        if not sel:
            return
        for idx in reversed(sel):
            if 0 <= idx < len(self.queue):
                self.queue.pop(idx)
                self.listbox.delete(idx)
        self._append_log("[-] Elemento(s) eliminado(s) de la lista.\n")

    def _on_listbox_double_click(self, event):
        try:
            idx = self.listbox.nearest(event.y)
            if 0 <= idx < len(self.queue):
                self.queue.pop(idx)
                self.listbox.delete(idx)
                self._append_log("[-] Elemento eliminado con doble clic.\n")
        except Exception:
            pass

    def descargar_todo_bg(self):
        if self._downloading:
            return
        if not self.queue:
            self._append_log("[!] La lista está vacía.\n")
            return
        self._downloading = True
        self._set_controls(False)

        def run_all():
            try:
                from descargador_musica import descargar_y_convertir_musica  # import tardío
                for item in self.queue:
                    if item.get("status") == "completado":
                        continue
                    # Nuevo ciclo progreso
                    self._progress_epoch += 1
                    local_epoch = self._progress_epoch
                    self._last_progress = 0.0
                    self.after(0, self._reset_progress)
                    self.after(0, lambda i=item: self._append_log(f"[↓] Descargando: {i.get('title') or i['url']}\n"))

                    def on_progress(frac: float):
                        adj = max(0.0, min(1.0, float(frac)))
                        def _apply():
                            if local_epoch != self._progress_epoch:
                                return
                            val = max(self._last_progress, adj)
                            self.progress.set(val)
                            self.progress_label.configure(text=f"Progreso: {int(val*100)}%")
                            self._last_progress = val
                        self.after(0, _apply)

                    def on_complete(_out_path: str):
                        item["status"] = "completado"
                        def _done():
                            if local_epoch != self._progress_epoch:
                                return
                            self.progress.set(1)
                            self.progress_label.configure(text="Progreso: 100%")
                            self._last_progress = 1.0
                        self.after(0, _done)
                        self.after(0, lambda i=item: self._append_log(f"[OK] Completado: {i.get('title') or i['url']}\n"))

                    try:
                        sel = (self.var_formato.get() or "MP3").lower()
                        if sel.startswith("mp4"):
                            kwargs = {"mode": "video", "video_quality_override": self.settings.get("video_quality", "720p")}
                        else:
                            kwargs = {"mode": "audio", "audio_format_override": "mp3", "audio_quality_override": self.settings.get("audio_quality", "192")}
                        descargar_y_convertir_musica(item["url"], on_progress=on_progress, on_complete=on_complete, **kwargs)
                    except Exception as e:
                        item["status"] = "error"
                        self.after(0, lambda i=item, err=e: self._append_log(f"[X] Error con {i.get('title') or i['url']}: {err}\n"))
                        continue

                self.after(0, lambda: self._append_log("[Fin] Lote finalizado.\n"))
            finally:
                self.after(0, lambda: (self._set_controls(True), setattr(self, "_downloading", False)))

        threading.Thread(target=run_all, daemon=True).start()

    def abrir_ajustes(self):
        top = ctk.CTkToplevel(self)
        top.title("Ajustes")
        top.geometry("360x260")
        top.grab_set()

        ctk.CTkLabel(top, text="Calidad de audio (MP3)").pack(pady=(10, 2))
        aq_var = tk.StringVar(value=self.settings.get("audio_quality", "192"))
        aq_menu = ctk.CTkOptionMenu(top, values=["128", "192", "320"], variable=aq_var, width=120)
        aq_menu.pack()

        ctk.CTkLabel(top, text="Hilos FFmpeg").pack(pady=(10, 2))
        th_var = tk.StringVar(value=self.settings.get("ffmpeg_threads", "2"))
        th_menu = ctk.CTkOptionMenu(top, values=["1", "2", "3", "4"], variable=th_var, width=120)
        th_menu.pack()

        ctk.CTkLabel(top, text="Calidad de video (MP4)").pack(pady=(10, 2))
        vq_var = tk.StringVar(value=self.settings.get("video_quality", "720p"))
        vq_menu = ctk.CTkOptionMenu(top, values=["best", "1080p", "720p", "480p", "360p"], variable=vq_var, width=120)
        vq_menu.pack()

        status = ctk.CTkLabel(top, text="")
        status.pack(pady=6)

        def save_and_close():
            self.settings["audio_quality"] = aq_var.get()
            self.settings["ffmpeg_threads"] = th_var.get()
            self.settings["video_quality"] = vq_var.get()
            save_settings(self.settings)
            status.configure(text="Ajustes guardados")
            self.after(600, top.destroy)

        btns = ctk.CTkFrame(top)
        btns.pack(pady=10)
        ctk.CTkButton(btns, text="Guardar", command=save_and_close).grid(row=0, column=0, padx=6)
        ctk.CTkButton(btns, text="Cancelar", command=top.destroy).grid(row=0, column=1, padx=6)


if __name__ == "__main__":
    app = App()
    app.mainloop()
