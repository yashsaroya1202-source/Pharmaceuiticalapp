"""PharmaPrint Inspector | modern desktop UI for academic packaging screening."""
from __future__ import annotations
import csv, json, sqlite3, datetime as dt
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import customtkinter as ctk
import cv2
from PIL import Image, ImageTk
from vision_engine import inspect, read_image, save_image, IMG_EXT, ROOT, DB_PATH

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

BG = "#080D18"; SIDEBAR = "#0D1525"; PANEL = "#111D30"; PANEL2 = "#17263D"
BORDER = "#243752"; TEXT = "#F1F6FF"; MUTED = "#91A4BF"; CYAN = "#48D8E8"
GREEN = "#35D39A"; AMBER = "#F4B860"; RED = "#FF647C"

class PharmaPrintApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("PharmaPrint Inspector | Vision Quality Suite")
        self.geometry("1500x960"); self.minsize(1180, 780); self.configure(fg_color=BG)
        try: self.iconbitmap(str(ROOT / "assets" / "pharmaprint_icon.ico"))
        except Exception: pass
        self.reference_path = self.sample_path = None
        self.reference = self.sample = self.result = None
        self.roi = None; self.batch_rows = []; self.preview_refs = {}
        self._init_db(); self._style_tree(); self._layout(); self.refresh_history()

    def _init_db(self):
        with sqlite3.connect(DB_PATH) as con:
            con.execute("""CREATE TABLE IF NOT EXISTS inspections(
              id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, reference TEXT, sample TEXT,
              band TEXT, score REAL, changed REAL, edge_pct REAL, status TEXT, report_path TEXT)""")

    def _style_tree(self):
        s = ttk.Style(self); s.theme_use("clam")
        s.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT,
                    rowheight=34, borderwidth=0, font=("Segoe UI", 10))
        s.configure("Treeview.Heading", background=PANEL2, foreground=CYAN,
                    relief="flat", font=("Segoe UI Semibold", 9))
        s.map("Treeview", background=[("selected", "#21445B")], foreground=[("selected", TEXT)])

    def _layout(self):
        self.grid_columnconfigure(1, weight=1); self.grid_rowconfigure(0, weight=1)
        side = ctk.CTkFrame(self, width=238, corner_radius=0, fg_color=SIDEBAR, border_width=0)
        side.grid(row=0, column=0, sticky="nsew"); side.grid_propagate(False)
        brand = ctk.CTkFrame(side, fg_color="transparent"); brand.pack(fill="x", padx=22, pady=(27,32))
        ctk.CTkLabel(brand, text="◈", text_color=CYAN, font=("Segoe UI", 34, "bold")).pack(anchor="w")
        ctk.CTkLabel(brand, text="PHARMA\nPRINT", justify="left", text_color=TEXT,
                     font=("Segoe UI", 23, "bold")).pack(anchor="w", pady=(3,0))
        ctk.CTkLabel(brand, text="VISION QUALITY SUITE  /  02.0", text_color=MUTED,
                     font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(8,0))
        ctk.CTkLabel(side, text="WORKSPACE", text_color="#607590", font=("Segoe UI",9,"bold")).pack(anchor="w",padx=22,pady=(0,9))
        self.nav = {}
        for key, label, glyph in [("work","Inspection Workbench","▦"),("batch","Batch Analysis","▤"),("history","Inspection Archive","◷")]:
            b = ctk.CTkButton(side, text=f"{glyph}     {label}", anchor="w", height=44,
                corner_radius=10, fg_color="transparent", hover_color=PANEL2, text_color=TEXT,
                font=("Segoe UI",11,"bold"), command=lambda k=key:self.show_page(k))
            b.pack(fill="x", padx=13, pady=4); self.nav[key] = b
        ctk.CTkFrame(side, height=1, fg_color=BORDER).pack(fill="x", padx=18, pady=22)
        ctk.CTkLabel(side, text="SYSTEM STATUS", text_color="#607590", font=("Segoe UI",9,"bold")).pack(anchor="w",padx=22)
        self.side_status = ctk.CTkLabel(side, text="●  LOCAL ENGINE READY", text_color=GREEN,
                                         font=("Segoe UI",10,"bold"))
        self.side_status.pack(anchor="w", padx=22, pady=(10,4))
        ctk.CTkLabel(side, text="Offline processing\nRGB inspection enabled\nUV / NIR: hardware dependent",
                     justify="left", text_color=MUTED, font=("Segoe UI",9),
                     ).pack(anchor="w", padx=22, pady=(3,0))
        ctk.CTkLabel(side, text="ACADEMIC PROTOTYPE\nNot a drug-authentication certificate", justify="left",
                     text_color="#647A96", font=("Segoe UI",8)).pack(side="bottom",anchor="w",padx=22,pady=22)

        self.main = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.main.grid(row=0,column=1,sticky="nsew",padx=25,pady=20)
        self.main.grid_columnconfigure(0,weight=1); self.main.grid_rowconfigure(1,weight=1)
        top = ctk.CTkFrame(self.main, fg_color="transparent"); top.grid(row=0,column=0,sticky="ew",pady=(0,16))
        titlebox = ctk.CTkFrame(top,fg_color="transparent"); titlebox.pack(side="left")
        ctk.CTkLabel(titlebox,text="Packaging intelligence",text_color=TEXT,font=("Segoe UI",27,"bold")).pack(anchor="w")
        ctk.CTkLabel(titlebox,text="MICRO-PRINT INSPECTION  /  EDGE VISION  /  QUALITY CONTROL",text_color=MUTED,font=("Segoe UI",9,"bold")).pack(anchor="w",pady=(4,0))
        self.clock_label = ctk.CTkLabel(top,text="●  SYSTEM ONLINE",text_color=GREEN,font=("Segoe UI",10,"bold"))
        self.clock_label.pack(side="right",padx=10)
        self.pages = ctk.CTkFrame(self.main,fg_color="transparent"); self.pages.grid(row=1,column=0,sticky="nsew")
        self.pages.grid_columnconfigure(0,weight=1); self.pages.grid_rowconfigure(0,weight=1)
        self._build_workbench(); self._build_batch(); self._build_history(); self.show_page("work")

    def show_page(self,key):
        for p in self.page_frames.values(): p.grid_forget()
        self.page_frames[key].grid(row=0,column=0,sticky="nsew")
        for k,b in self.nav.items(): b.configure(fg_color=PANEL2 if k==key else "transparent",text_color=CYAN if k==key else TEXT)

    def _button(self,parent,text,command,primary=False):
        return ctk.CTkButton(parent,text=text,command=command,height=38,corner_radius=9,
            fg_color=CYAN if primary else PANEL2,hover_color="#2BB8CA" if primary else "#243A57",
            text_color="#07111F" if primary else TEXT,font=("Segoe UI",10,"bold"))

    def _card(self,parent,title,sub=None):
        f=ctk.CTkFrame(parent,fg_color=PANEL,corner_radius=14,border_width=1,border_color=BORDER)
        ctk.CTkLabel(f,text=title,text_color=MUTED,font=("Segoe UI",9,"bold")).pack(anchor="w",padx=15,pady=(12,2))
        if sub: ctk.CTkLabel(f,text=sub,text_color="#657B98",font=("Segoe UI",8)).pack(anchor="w",padx=15)
        return f

    def _build_workbench(self):
        self.page_frames={}
        page=ctk.CTkFrame(self.pages,fg_color="transparent"); self.page_frames["work"]=page
        page.grid_columnconfigure((0,1,2,3),weight=1); page.grid_rowconfigure(2,weight=1)
        toolbar=ctk.CTkFrame(page,fg_color=PANEL,corner_radius=13,border_width=1,border_color=BORDER)
        toolbar.grid(row=0,column=0,columnspan=4,sticky="ew",pady=(0,13))
        for txt,cmd,pri in [("＋  Reference",self.load_reference,False),("＋  Sample",self.load_sample,False),("◎  Camera",self.capture_camera,False),("⌖  Select ROI",self.enable_roi,False),("Run Inspection  →",self.run_inspection,True)]:
            self._button(toolbar,txt,cmd,pri).pack(side="left",padx=7,pady=9)
        self.band=ctk.StringVar(value="RGB / Visible")
        ctk.CTkLabel(toolbar,text="BAND",text_color=MUTED,font=("Segoe UI",8,"bold")).pack(side="left",padx=(14,5))
        ctk.CTkOptionMenu(toolbar,values=["RGB / Visible","UV capture","NIR capture"],variable=self.band,width=130,height=32,fg_color=PANEL2,button_color="#28415E").pack(side="left",padx=(0,8))
        self.threshold=ctk.IntVar(value=27)
        ctk.CTkLabel(toolbar,text="SENSITIVITY",text_color=MUTED,font=("Segoe UI",8,"bold")).pack(side="left",padx=(7,5))
        ctk.CTkSlider(toolbar,from_=8,to=70,variable=self.threshold,width=105,progress_color=CYAN,button_color=CYAN).pack(side="left",padx=4)
        self.threshold_text=ctk.CTkLabel(toolbar,text="27",text_color=CYAN,width=24);self.threshold_text.pack(side="left")
        self.threshold.trace_add("write",lambda *_:self.threshold_text.configure(text=str(self.threshold.get())))

        self.metric_values=[]
        for i,(name,unit) in enumerate([("STRUCTURAL SIMILARITY","%"),("CHANGED PIXELS","%"),("EDGE MISMATCH","%"),("SHARPNESS RATIO","%")]):
            card=self._card(page,name,"LIVE INSPECTION METRIC");card.grid(row=1,column=i,sticky="ew",padx=(0 if i==0 else 8,0),pady=(0,13))
            val=ctk.CTkLabel(card,text="—",text_color=CYAN,font=("Segoe UI",26,"bold"));val.pack(anchor="w",padx=15,pady=(5,13));self.metric_values.append(val)
        preview=ctk.CTkFrame(page,fg_color="transparent");preview.grid(row=2,column=0,columnspan=4,sticky="nsew")
        preview.grid_columnconfigure((0,1),weight=1);preview.grid_rowconfigure((0,1),weight=1)
        self.preview_labels={}
        for i,(key,title,desc) in enumerate([("reference","REFERENCE MASTER","Trusted packaging baseline"),("sample","LIVE SAMPLE","Captured / uploaded package"),("overlay","DEFECT OVERLAY","Flagged local print deviations"),("heatmap","DIFFERENCE MAP","Pixel-level comparison response")]):
            card=self._card(preview,title,desc);card.grid(row=i//2,column=i%2,sticky="nsew",padx=(0,8) if i%2==0 else (8,0),pady=(0,8) if i//2==0 else (8,0))
            lab=ctk.CTkLabel(card,text="AWAITING IMAGE INPUT",text_color="#607590",font=("Segoe UI",10,"bold"),height=170)
            lab.pack(fill="both",expand=True,padx=10,pady=8);self.preview_labels[key]=lab
        result=ctk.CTkFrame(page,fg_color=PANEL,corner_radius=13,border_width=1,border_color=BORDER)
        result.grid(row=3,column=0,columnspan=4,sticky="ew",pady=(5,0))
        self.finding=ctk.CTkLabel(result,text="READY  /  Load a trusted reference and sample image to begin.",text_color=MUTED,anchor="w",font=("Segoe UI",10))
        self.finding.pack(side="left",fill="x",expand=True,padx=15,pady=13)
        self._button(result,"Export Report",self.export_report).pack(side="right",padx=12,pady=7)

    def _build_batch(self):
        p=ctk.CTkFrame(self.pages,fg_color="transparent");self.page_frames["batch"]=p;p.grid_columnconfigure(0,weight=1);p.grid_rowconfigure(1,weight=1)
        head=self._card(p,"BATCH QUALITY SCREENING","Run the same trusted baseline against a folder of package images")
        head.grid(row=0,column=0,sticky="ew",pady=(0,12))
        self._button(head,"Choose Folder & Inspect",self.batch_inspection,True).pack(anchor="w",padx=14,pady=12)
        box=ctk.CTkFrame(p,fg_color=PANEL,corner_radius=13,border_width=1,border_color=BORDER);box.grid(row=1,column=0,sticky="nsew")
        cols=("file","score","changed","edge","flag");self.batch_tree=ttk.Treeview(box,columns=cols,show="headings")
        for c,t,w in zip(cols,["SAMPLE FILE","SIMILARITY %","CHANGED AREA %","EDGE MISMATCH %","SCREENING STATUS"],[360,140,150,150,300]):self.batch_tree.heading(c,text=t);self.batch_tree.column(c,width=w,anchor="w")
        self.batch_tree.pack(fill="both",expand=True,padx=12,pady=12)
        self._button(box,"Export Batch CSV",self.export_batch).pack(anchor="e",padx=12,pady=(0,12))

    def _build_history(self):
        p=ctk.CTkFrame(self.pages,fg_color="transparent");self.page_frames["history"]=p;p.grid_columnconfigure(0,weight=1);p.grid_rowconfigure(1,weight=1)
        h=self._card(p,"INSPECTION ARCHIVE","Local history stored on this Windows device")
        h.grid(row=0,column=0,sticky="ew",pady=(0,12));self._button(h,"↻  Refresh Archive",self.refresh_history).pack(anchor="w",padx=14,pady=12)
        box=ctk.CTkFrame(p,fg_color=PANEL,corner_radius=13,border_width=1,border_color=BORDER);box.grid(row=1,column=0,sticky="nsew")
        cols=("date","sample","band","score","changed","status");self.history_tree=ttk.Treeview(box,columns=cols,show="headings")
        for c,t,w in zip(cols,["DATE / TIME","SAMPLE IMAGE","BAND","SIMILARITY","CHANGED AREA","RESULT"],[190,300,120,120,140,330]):self.history_tree.heading(c,text=t);self.history_tree.column(c,width=w,anchor="w")
        self.history_tree.pack(fill="both",expand=True,padx=12,pady=12)

    def _choose(self,title):return filedialog.askopenfilename(title=title,filetypes=[("Images","*.png *.jpg *.jpeg *.bmp *.tif *.tiff")])
    def load_reference(self):
        p=self._choose("Choose verified reference packaging")
        if p:
            try:self.reference=read_image(p);self.reference_path=p;self._show("reference",self.reference);self.finding.configure(text="REFERENCE LOADED  /  "+Path(p).name)
            except Exception as e:messagebox.showerror("Image error",str(e))
    def load_sample(self):
        p=self._choose("Choose package sample")
        if p:
            try:self.sample=read_image(p);self.sample_path=p;self._show("sample",self.sample);self.finding.configure(text="SAMPLE LOADED  /  "+Path(p).name)
            except Exception as e:messagebox.showerror("Image error",str(e))
    def capture_camera(self):
        cap=cv2.VideoCapture(0)
        if not cap.isOpened():messagebox.showerror("Camera unavailable","Connect a webcam or USB microscope camera.");return
        ok,frame=cap.read();cap.release()
        if not ok:messagebox.showerror("Capture failed","No camera frame received.");return
        p=filedialog.asksaveasfilename(defaultextension=".png",initialfile="package_capture.png",filetypes=[("PNG","*.png"),("JPEG","*.jpg")])
        if p:
            save_image(p,frame);self.sample=frame;self.sample_path=p;self._show("sample",frame)
    def _show(self,key,img):
        if key not in self.preview_labels:return
        rgb=cv2.cvtColor(img,cv2.COLOR_BGR2RGB);pil=Image.fromarray(rgb);pil.thumbnail((620,205),Image.Resampling.LANCZOS)
        photo=ctk.CTkImage(light_image=pil,dark_image=pil,size=pil.size);self.preview_refs[key]=photo
        self.preview_labels[key].configure(image=photo,text="")
    def enable_roi(self):
        if self.sample is None:messagebox.showinfo("Sample required","Load a sample image first.");return
        win=ctk.CTkToplevel(self);win.title("Select micro-print ROI");win.geometry("920x700")
        ctk.CTkLabel(win,text="Drag over the micro-print area, then apply selection.").pack(pady=10)
        rgb=cv2.cvtColor(self.sample,cv2.COLOR_BGR2RGB);im=Image.fromarray(rgb);im.thumbnail((860,560),Image.Resampling.LANCZOS)
        ph=ImageTk.PhotoImage(im);can=tk.Canvas(win,width=im.width,height=im.height,bg="#111D30",highlightthickness=0);can.pack()
        can.create_image(0,0,image=ph,anchor="nw");win._photo=ph;start=[None];rect=[None]
        def down(e):start[0]=(e.x,e.y);rect[0]=can.create_rectangle(e.x,e.y,e.x,e.y,outline="#48D8E8",width=2)
        def drag(e):
            if rect[0]:can.coords(rect[0],*start[0],e.x,e.y)
        can.bind("<Button-1>",down);can.bind("<B1-Motion>",drag)
        def apply():
            if not rect[0]:return
            x1,y1,x2,y2=can.coords(rect[0]);sx=im.width/self.sample.shape[1];sy=im.height/self.sample.shape[0]
            self.roi=(x1/sx/self.sample.shape[1],y1/sy/self.sample.shape[0],x2/sx/self.sample.shape[1],y2/sy/self.sample.shape[0]);win.destroy()
            self.finding.configure(text="MICRO-PRINT ROI SELECTED  /  Run inspection to analyze selected region")
        self._button(win,"Apply ROI",apply,True).pack(pady=10)
    def run_inspection(self):
        if self.reference is None or self.sample is None:messagebox.showwarning("Images required","Load reference and sample images first.");return
        try:
            r=inspect(self.reference,self.sample,self.threshold.get(),3,self.roi,True);self.result=r
            vals=[f"{r['score']:.1f}%",f"{r['changed']:.2f}%",f"{r['edge_pct']:.2f}%",f"{r['sharp_ratio']:.0f}%"]
            for lab,val in zip(self.metric_values,vals):lab.configure(text=val)
            for k in ("reference","sample","overlay","heatmap"):self._show(k,r[k])
            status="LOW DIFFERENCE — REVIEW SAMPLE" if r['score']>=94 and r['changed']<4 else ("REVIEW REQUIRED — MODERATE DEVIATION" if r['score']>=82 and r['changed']<14 else "HIGH DIFFERENCE — MANUAL VERIFICATION")
            self.finding.configure(text=f"{status}   •   {len(r['regions'])} regions flagged   •   {r['alignment']}   •   {r['width']} × {r['height']} px   |   Screening aid only, not proof of authenticity.")
            self._save_history(r,status);self.refresh_history();self.show_page("work")
        except Exception as e:messagebox.showerror("Inspection error",str(e))
    def _save_history(self,r,status):
        with sqlite3.connect(DB_PATH) as con:con.execute("INSERT INTO inspections(created_at,reference,sample,band,score,changed,edge_pct,status) VALUES(?,?,?,?,?,?,?,?)",(dt.datetime.now().isoformat(timespec="seconds"),self.reference_path,self.sample_path,self.band.get(),r['score'],r['changed'],r['edge_pct'],status))
    def refresh_history(self):
        if not hasattr(self,"history_tree"):return
        for x in self.history_tree.get_children():self.history_tree.delete(x)
        with sqlite3.connect(DB_PATH) as con:rows=con.execute("SELECT created_at,sample,band,score,changed,status FROM inspections ORDER BY id DESC LIMIT 500").fetchall()
        for r in rows:self.history_tree.insert("","end",values=(r[0],Path(r[1]).name if r[1] else "",r[2],f"{r[3]:.1f}%",f"{r[4]:.2f}%",r[5]))
    def batch_inspection(self):
        if self.reference is None:messagebox.showwarning("Reference required","Load a reference image first.");return
        folder=filedialog.askdirectory(title="Choose folder of package samples")
        if not folder:return
        for x in self.batch_tree.get_children():self.batch_tree.delete(x)
        self.batch_rows=[]
        for p in Path(folder).iterdir():
            if not p.is_file() or p.suffix.lower() not in IMG_EXT:continue
            try:
                r=inspect(self.reference,read_image(p),self.threshold.get(),3,None,True)
                flag="LOW DIFFERENCE" if r['score']>=94 and r['changed']<4 else ("REVIEW" if r['score']>=82 and r['changed']<14 else "HIGH DIFFERENCE — REVIEW")
                row={"sample":str(p),"similarity_pct":round(r['score'],2),"changed_area_pct":round(r['changed'],2),"edge_mismatch_pct":round(r['edge_pct'],2),"status":flag};self.batch_rows.append(row)
                self.batch_tree.insert("","end",values=(p.name,f"{r['score']:.2f}",f"{r['changed']:.2f}",f"{r['edge_pct']:.2f}",flag));self._save_history(r,flag)
            except Exception as e:self.batch_tree.insert("","end",values=(p.name,"ERROR","—","—",str(e)[:70]))
        self.refresh_history();self.show_page("batch")
    def export_report(self):
        if self.result is None:messagebox.showinfo("No result","Run an inspection first.");return
        p=filedialog.asksaveasfilename(defaultextension=".json",initialfile="pharmaprint_report.json",filetypes=[("JSON","*.json"),("CSV","*.csv"),("Text","*.txt")])
        if not p:return
        r=self.result;data={"application":"PharmaPrint Inspector v2.0","generated_at":dt.datetime.now().isoformat(timespec="seconds"),"reference_image":self.reference_path,"sample_image":self.sample_path,"band_label":self.band.get(),"similarity_pct":round(r['score'],3),"changed_area_pct":round(r['changed'],3),"edge_mismatch_pct":round(r['edge_pct'],3),"sharpness_ratio_pct":round(r['sharp_ratio'],3),"alignment":r['alignment'],"highlighted_regions":len(r['regions']),"interpretation":"Visual screening only; human verification required.","spectral_note":"UV/NIR require compatible sensors and separately captured images. Band selection does not convert RGB data."}
        try:
            if p.lower().endswith('.json'):Path(p).write_text(json.dumps(data,indent=2),encoding='utf-8')
            elif p.lower().endswith('.csv'):
                with open(p,'w',newline='',encoding='utf-8-sig') as f:w=csv.writer(f);w.writerow(["Metric","Value"]);w.writerows(data.items())
            else:Path(p).write_text("PHARMAPRINT INSPECTOR REPORT\n"+"\n".join(f"{k}: {v}" for k,v in data.items()),encoding='utf-8')
            save_image(str(Path(p).with_name(Path(p).stem+"_overlay.png")),r['overlay']);messagebox.showinfo("Export complete",f"Report and annotated overlay saved.\n{p}")
        except Exception as e:messagebox.showerror("Export failed",str(e))
    def export_batch(self):
        if not self.batch_rows:messagebox.showinfo("No data","Run batch inspection first.");return
        p=filedialog.asksaveasfilename(defaultextension='.csv',initialfile='pharmaprint_batch.csv',filetypes=[('CSV','*.csv')])
        if p:
            with open(p,'w',newline='',encoding='utf-8-sig') as f:w=csv.DictWriter(f,fieldnames=self.batch_rows[0].keys());w.writeheader();w.writerows(self.batch_rows)
            messagebox.showinfo("Export complete",p)

if __name__ == "__main__":
    app=PharmaPrintApp();app.mainloop()
