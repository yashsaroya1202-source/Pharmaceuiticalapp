"""PharmaPrint Inspector - dedicated academic packaging micro-print screening app.
RGB image comparison prototype; not a pharmaceutical authenticity certification tool.
"""
from __future__ import annotations
import os, csv, json, sqlite3, datetime as dt, threading, queue
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import cv2
import numpy as np
from PIL import Image, ImageTk

APP_TITLE = "PHARMAPRINT INSPECTOR"
ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "inspection_history.db"
IMG_EXT = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff")
C = {"bg":"#0b1020", "panel":"#131d30", "panel2":"#1b2940", "line":"#2b3b55", "text":"#edf4ff", "muted":"#9aacc5", "cyan":"#55d6e8", "green":"#4bd4a0", "amber":"#ffbd66", "red":"#ff6b7a"}


def read_image(path):
    # np.fromfile + imdecode also supports many non-ASCII Windows paths.
    data = np.fromfile(str(path), dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"Could not open image: {path}")
    return img


def save_image(path, image):
    ext = Path(path).suffix or ".png"
    ok, data = cv2.imencode(ext, image)
    if not ok:
        raise ValueError("Could not encode output image")
    data.tofile(str(path))


def align_sample(reference, sample):
    h, w = reference.shape[:2]
    resized = cv2.resize(sample, (w, h), interpolation=cv2.INTER_AREA)
    method, count = "Resize alignment", 0
    rg, sg = cv2.cvtColor(reference, cv2.COLOR_BGR2GRAY), cv2.cvtColor(sample, cv2.COLOR_BGR2GRAY)
    orb = cv2.ORB_create(nfeatures=1800)
    kp1, d1 = orb.detectAndCompute(rg, None)
    kp2, d2 = orb.detectAndCompute(sg, None)
    if d1 is not None and d2 is not None and len(kp1) >= 8 and len(kp2) >= 8:
        pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(d1, d2, k=2)
        good = [m for pair in pairs if len(pair) == 2 for m, n in [pair] if m.distance < .74*n.distance]
        count = len(good)
        if count >= 8:
            src = np.float32([kp2[m.trainIdx].pt for m in good]).reshape(-1,1,2)
            dst = np.float32([kp1[m.queryIdx].pt for m in good]).reshape(-1,1,2)
            H, _ = cv2.findHomography(src, dst, cv2.RANSAC, 4.0)
            if H is not None:
                resized = cv2.warpPerspective(sample, H, (w,h), flags=cv2.INTER_LINEAR,
                                              borderMode=cv2.BORDER_REPLICATE)
                method = "ORB feature alignment"
    return resized, method, count


def inspect(reference, sample, threshold=27, blur=3, roi=None, align=True):
    if reference is None or sample is None:
        raise ValueError("Both reference and sample images are required")
    if align:
        aligned, method, matches = align_sample(reference, sample)
    else:
        aligned = cv2.resize(sample, (reference.shape[1], reference.shape[0]))
        method, matches = "Resize only", 0
    h, w = reference.shape[:2]
    if roi:
        x1, y1, x2, y2 = roi
        x1, x2 = sorted((max(0,min(w-1,int(x1*w))), max(1,min(w,int(x2*w)))))
        y1, y2 = sorted((max(0,min(h-1,int(y1*h))), max(1,min(h,int(y2*h)))))
        if x2-x1 < 8 or y2-y1 < 8:
            raise ValueError("Selected inspection area is too small")
        ref_roi, sam_roi = reference[y1:y2,x1:x2], aligned[y1:y2,x1:x2]
        offset = (x1,y1)
    else:
        ref_roi, sam_roi, offset = reference, aligned, (0,0)
    rg0 = cv2.cvtColor(ref_roi, cv2.COLOR_BGR2GRAY)
    sg0 = cv2.cvtColor(sam_roi, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8,8))
    rg, sg = clahe.apply(rg0), clahe.apply(sg0)
    diff = cv2.absdiff(rg, sg)
    k = max(1, int(blur)); k += (k % 2 == 0)
    smooth = cv2.GaussianBlur(diff, (k,k), 0) if k > 1 else diff
    _, mask = cv2.threshold(smooth, int(threshold), 255, cv2.THRESH_BINARY)
    kernel = np.ones((3,3), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)
    edges_a, edges_b = cv2.Canny(rg,65,150), cv2.Canny(sg,65,150)
    edge_xor = cv2.bitwise_xor(edges_a, edges_b)
    changed = float(np.count_nonzero(mask)*100/mask.size)
    edge_pct = float(np.count_nonzero(edge_xor)*100/edge_xor.size)
    sharp_ref = float(cv2.Laplacian(rg0,cv2.CV_64F).var())
    sharp_sam = float(cv2.Laplacian(sg0,cv2.CV_64F).var())
    sharp_ratio = min(999.0,100*sharp_sam/sharp_ref) if sharp_ref > 1e-9 else 0.0
    # SSIM-style local structural similarity approximation.
    a,b = rg.astype(np.float32),sg.astype(np.float32)
    ma,mb = cv2.GaussianBlur(a,(11,11),1.5),cv2.GaussianBlur(b,(11,11),1.5)
    va = cv2.GaussianBlur(a*a,(11,11),1.5)-ma*ma
    vb = cv2.GaussianBlur(b*b,(11,11),1.5)-mb*mb
    cov = cv2.GaussianBlur(a*b,(11,11),1.5)-ma*mb
    ssim_map = ((2*ma*mb+6.5025)*(2*cov+58.5225))/((ma*ma+mb*mb+6.5025)*(va+vb+58.5225)+1e-9)
    score = float(np.clip(np.mean(ssim_map),-1,1)*100)
    heat = cv2.applyColorMap(diff,cv2.COLORMAP_TURBO)
    overlay = sam_roi.copy(); red = np.zeros_like(overlay); red[:,:,2]=255
    m = mask>0
    overlay[m] = cv2.addWeighted(overlay,.38,red,.62,0)[m]
    contours,_ = cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    regions = [cv2.boundingRect(c) for c in contours if cv2.contourArea(c)>=12]
    regions = sorted(regions,key=lambda z:z[2]*z[3],reverse=True)[:30]
    for x,y,rw,rh in regions:
        cv2.rectangle(overlay,(x,y),(x+rw,y+rh),(0,230,255),1)
    # Full-size sample preview with ROI rectangle, if ROI is active.
    sample_marked = aligned.copy()
    if roi:
        x1,y1=offset; x2=x1+ref_roi.shape[1]; y2=y1+ref_roi.shape[0]
        cv2.rectangle(sample_marked,(x1,y1),(x2,y2),(0,220,255),2)
    return {"reference":ref_roi,"sample":sam_roi,"aligned_full":sample_marked,"overlay":overlay,
            "heatmap":heat,"mask":mask,"edge_xor":edge_xor,"score":score,"changed":changed,
            "edge_pct":edge_pct,"sharp_ref":sharp_ref,"sharp_sample":sharp_sam,
            "sharp_ratio":sharp_ratio,"alignment":method,"matches":matches,
            "regions":regions,"width":ref_roi.shape[1],"height":ref_roi.shape[0]}


class PharmaPrintApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE + " | Packaging Micro-Print Workstation")
        self.geometry("1440x940"); self.minsize(1120,760); self.configure(bg=C["bg"])
        self.reference_path=None; self.sample_path=None; self.reference=None; self.sample=None
        self.result=None; self.batch_rows=[]; self.roi=None; self.photo_refs={}; self.canvas_image=None
        self._init_db(); self._style(); self._build(); self.refresh_history()

    def _init_db(self):
        with sqlite3.connect(DB_PATH) as con:
            con.execute("""CREATE TABLE IF NOT EXISTS inspections(
                id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, reference TEXT, sample TEXT,
                band TEXT, score REAL, changed REAL, edge_pct REAL, status TEXT, report_path TEXT)""")

    def _style(self):
        s=ttk.Style(self)
        try:s.theme_use("clam")
        except tk.TclError:pass
        s.configure(".",background=C["bg"],foreground=C["text"],font=("Segoe UI",10))
        s.configure("TFrame",background=C["bg"]); s.configure("Panel.TFrame",background=C["panel"])
        s.configure("TLabel",background=C["bg"],foreground=C["text"])
        s.configure("Muted.TLabel",background=C["bg"],foreground=C["muted"],font=("Segoe UI",9))
        s.configure("Panel.TLabel",background=C["panel"],foreground=C["text"])
        s.configure("Title.TLabel",background=C["bg"],foreground=C["text"],font=("Segoe UI",23,"bold"))
        s.configure("Metric.TLabel",background=C["panel"],foreground=C["cyan"],font=("Segoe UI",21,"bold"))
        s.configure("TButton",padding=9,font=("Segoe UI",9,"bold"),background=C["panel2"],foreground=C["text"])
        s.map("TButton",background=[("active",C["cyan"])],foreground=[("active",C["bg"])])
        s.configure("TNotebook",background=C["bg"],borderwidth=0)
        s.configure("TNotebook.Tab",background=C["panel2"],foreground=C["text"],padding=(16,9))
        s.map("TNotebook.Tab",background=[("selected",C["cyan"])],foreground=[("selected",C["bg"])])
        s.configure("Treeview",background=C["panel"],fieldbackground=C["panel"],foreground=C["text"],rowheight=27)
        s.configure("Treeview.Heading",background=C["panel2"],foreground=C["text"])

    def _build(self):
        head=ttk.Frame(self,padding=(22,16,22,8));head.pack(fill="x")
        ttk.Label(head,text="PHARMAPRINT INSPECTOR",style="Title.TLabel").pack(anchor="w")
        ttk.Label(head,text="PHARMACEUTICAL PACKAGING  /  MICRO-PRINT QUALITY SCREENING  /  EDGE VISION",
                  style="Muted.TLabel").pack(anchor="w",pady=(3,0))
        actions=ttk.Frame(self,padding=(22,10,22,8));actions.pack(fill="x")
        for label,cmd in [("Load Trusted Reference",self.load_reference),("Load Package Sample",self.load_sample),
                          ("Capture Camera",self.capture_camera),("Inspect Package",self.run_inspection),
                          ("Select Micro-Print ROI",self.enable_roi),("Clear ROI",self.clear_roi)]:
            ttk.Button(actions,text=label,command=cmd).pack(side="left",padx=(0,7))
        self.status=tk.StringVar(value="READY  •  Load a trusted package image and a sample to begin.")
        ttk.Label(self,textvariable=self.status,style="Muted.TLabel").pack(anchor="w",padx=24,pady=(0,7))
        opts=ttk.Frame(self,padding=(22,2,22,10));opts.pack(fill="x")
        ttk.Label(opts,text="Image band:").pack(side="left")
        self.band=tk.StringVar(value="RGB / Visible")
        ttk.Combobox(opts,textvariable=self.band,values=["RGB / Visible","UV capture","NIR capture"],state="readonly",width=17).pack(side="left",padx=7)
        ttk.Label(opts,text="Difference threshold:").pack(side="left",padx=(18,4))
        self.threshold=tk.IntVar(value=27)
        ttk.Scale(opts,from_=8,to=70,variable=self.threshold,orient="horizontal",length=150).pack(side="left")
        self.threshold_label=ttk.Label(opts,text="27");self.threshold_label.pack(side="left",padx=5)
        self.threshold.trace_add("write",lambda *_:self.threshold_label.configure(text=str(self.threshold.get())))
        ttk.Label(opts,text="Blur:").pack(side="left",padx=(16,4))
        self.blur=tk.IntVar(value=3);ttk.Spinbox(opts,from_=1,to=11,increment=2,textvariable=self.blur,width=4).pack(side="left")
        self.align=tk.BooleanVar(value=True);ttk.Checkbutton(opts,text="Auto alignment",variable=self.align).pack(side="left",padx=15)
        self.nb=ttk.Notebook(self);self.nb.pack(fill="both",expand=True,padx=20,pady=(0,12))
        self.dashboard=ttk.Frame(self.nb);self.history_tab=ttk.Frame(self.nb);self.batch_tab=ttk.Frame(self.nb)
        self.nb.add(self.dashboard,text="Inspection Workbench");self.nb.add(self.batch_tab,text="Batch Inspection");self.nb.add(self.history_tab,text="Inspection History")
        self._build_dashboard();self._build_batch();self._build_history()
        ttk.Label(self,text="LOCAL PROCESSING • RGB comparison is implemented • UV/NIR require compatible camera + separately captured band images",
                  style="Muted.TLabel").pack(anchor="w",padx=24,pady=(0,12))

    def _build_dashboard(self):
        cards=ttk.Frame(self.dashboard,padding=(10,10,10,6));cards.pack(fill="x")
        self.metric_labels=[]
        for title in ["STRUCTURAL SIMILARITY","CHANGED PIXELS","EDGE MISMATCH","SHARPNESS RATIO"]:
            card=ttk.Frame(cards,style="Panel.TFrame",padding=12);card.pack(side="left",fill="x",expand=True,padx=5)
            ttk.Label(card,text=title,style="Panel.TLabel").pack(anchor="w")
            v=ttk.Label(card,text="—",style="Metric.TLabel");v.pack(anchor="w",pady=(7,0));self.metric_labels.append(v)
        grid=ttk.Frame(self.dashboard,padding=(10,2,10,8));grid.pack(fill="both",expand=True)
        self.preview_labels={}
        for i,(key,title) in enumerate([("reference","TRUSTED MICRO-PRINT"),("sample","INSPECTED SAMPLE ROI"),
                                        ("overlay","FLAGGED PRINT REGIONS"),("heatmap","DIFFERENCE HEATMAP")]):
            panel=ttk.Frame(grid,style="Panel.TFrame",padding=8);panel.grid(row=i//2,column=i%2,sticky="nsew",padx=5,pady=5)
            ttk.Label(panel,text=title,style="Panel.TLabel").pack(anchor="w")
            lab=ttk.Label(panel,text="Load images and run inspection",style="Panel.TLabel",anchor="center")
            lab.pack(fill="both",expand=True,pady=(6,0));self.preview_labels[key]=lab
        grid.columnconfigure(0,weight=1);grid.columnconfigure(1,weight=1);grid.rowconfigure(0,weight=1);grid.rowconfigure(1,weight=1)
        self.finding=tk.StringVar(value="No inspection performed yet.")
        ttk.Label(self.dashboard,textvariable=self.finding,style="Muted.TLabel",wraplength=1300).pack(fill="x",padx=16,pady=(0,10))
        ttk.Button(self.dashboard,text="Export Inspection Report",command=self.export_report).pack(anchor="e",padx=16,pady=(0,10))

    def _build_batch(self):
        frame=ttk.Frame(self.batch_tab,padding=12);frame.pack(fill="both",expand=True)
        ttk.Button(frame,text="Choose Folder & Run Batch Inspection",command=self.batch_inspection).pack(anchor="w",pady=(0,10))
        cols=("file","score","changed","edge","flag")
        self.batch_tree=ttk.Treeview(frame,columns=cols,show="headings")
        for col,title,width in zip(cols,["Sample file","Similarity %","Changed area %","Edge mismatch %","Screening status"],[360,150,150,150,280]):
            self.batch_tree.heading(col,text=title);self.batch_tree.column(col,width=width,anchor="w")
        self.batch_tree.pack(fill="both",expand=True)
        ttk.Button(frame,text="Export Batch CSV",command=self.export_batch).pack(anchor="e",pady=8)

    def _build_history(self):
        frame=ttk.Frame(self.history_tab,padding=12);frame.pack(fill="both",expand=True)
        ttk.Button(frame,text="Refresh History",command=self.refresh_history).pack(anchor="w",pady=(0,10))
        cols=("date","sample","band","score","changed","status")
        self.history_tree=ttk.Treeview(frame,columns=cols,show="headings")
        for col,title,width in zip(cols,["Date / Time","Sample image","Band label","Similarity","Changed area","Result"],[190,350,130,120,130,260]):
            self.history_tree.heading(col,text=title);self.history_tree.column(col,width=width,anchor="w")
        self.history_tree.pack(fill="both",expand=True)

    def load_reference(self):
        p=filedialog.askopenfilename(title="Choose verified reference packaging image",filetypes=[("Image files","*.png *.jpg *.jpeg *.bmp *.tif *.tiff")])
        if p:
            try:self.reference=read_image(p);self.reference_path=p;self._show("reference",self.reference);self.status.set("TRUSTED REFERENCE LOADED  •  "+Path(p).name)
            except Exception as e:messagebox.showerror("Image error",str(e))

    def load_sample(self):
        p=filedialog.askopenfilename(title="Choose package sample image",filetypes=[("Image files","*.png *.jpg *.jpeg *.bmp *.tif *.tiff")])
        if p:
            try:
                self.sample=read_image(p);self.sample_path=p;self._show("sample",self.sample);self.status.set("PACKAGE SAMPLE LOADED  •  "+Path(p).name)
            except Exception as e:messagebox.showerror("Image error",str(e))

    def capture_camera(self):
        cap=cv2.VideoCapture(0)
        if not cap.isOpened():
            messagebox.showerror("Camera unavailable","No camera was detected. Connect a USB microscope/webcam and try again.");return
        try:
            ok,frame=cap.read()
        finally:cap.release()
        if not ok:
            messagebox.showerror("Capture failed","The camera opened but no frame was received.");return
        path=filedialog.asksaveasfilename(title="Save captured package image",defaultextension=".png",initialfile="package_capture.png",filetypes=[("PNG image","*.png"),("JPEG image","*.jpg")])
        if path:
            try:
                save_image(path,frame);self.sample=frame;self.sample_path=path;self._show("sample",frame)
                self.status.set("CAMERA CAPTURE SAVED  •  "+Path(path).name)
            except Exception as e:messagebox.showerror("Save failed",str(e))

    def _show(self,key,image):
        if key not in self.preview_labels:return
        rgb=cv2.cvtColor(image,cv2.COLOR_BGR2RGB);pil=Image.fromarray(rgb);pil.thumbnail((600,300),Image.Resampling.LANCZOS)
        canvas=Image.new("RGB",(600,300),(19,29,48));canvas.paste(pil,((600-pil.width)//2,(300-pil.height)//2))
        photo=ImageTk.PhotoImage(canvas);self.photo_refs[key]=photo
        self.preview_labels[key].configure(image=photo,text="")

    def enable_roi(self):
        if self.sample is None or self.reference is None:
            messagebox.showinfo("Images required","Load both reference and sample images first.");return
        self.roi_window=tk.Toplevel(self);self.roi_window.title("Select micro-print inspection area");self.roi_window.configure(bg=C["bg"])
        ttk.Label(self.roi_window,text="Drag a rectangle around the micro-print on the SAMPLE image, then click Apply ROI.").pack(padx=12,pady=10)
        rgb=cv2.cvtColor(self.sample,cv2.COLOR_BGR2RGB);im=Image.fromarray(rgb);im.thumbnail((900,600),Image.Resampling.LANCZOS)
        self.roi_scale=(im.width/self.sample.shape[1],im.height/self.sample.shape[0])
        self.roi_photo=ImageTk.PhotoImage(im);self.roi_canvas=tk.Canvas(self.roi_window,width=im.width,height=im.height,bg=C["panel"],highlightthickness=0)
        self.roi_canvas.pack(padx=12,pady=5);self.roi_canvas.create_image(0,0,image=self.roi_photo,anchor="nw")
        self.roi_start=None;self.roi_rect=None
        self.roi_canvas.bind("<ButtonPress-1>",self._roi_start);self.roi_canvas.bind("<B1-Motion>",self._roi_drag)
        self.roi_canvas.bind("<ButtonRelease-1>",self._roi_end)
        ttk.Button(self.roi_window,text="Apply ROI",command=self._apply_roi).pack(pady=10)

    def _roi_start(self,event):
        self.roi_start=(event.x,event.y)
        if self.roi_rect:self.roi_canvas.delete(self.roi_rect)
        self.roi_rect=self.roi_canvas.create_rectangle(event.x,event.y,event.x,event.y,outline="#ffcc55",width=2)
    def _roi_drag(self,event):
        if self.roi_start and self.roi_rect:self.roi_canvas.coords(self.roi_rect,*self.roi_start,event.x,event.y)
    def _roi_end(self,event):self._roi_drag(event)
    def _apply_roi(self):
        if not self.roi_start or not self.roi_rect:
            messagebox.showwarning("ROI missing","Drag to select an area first.");return
        x1,y1,x2,y2=self.roi_canvas.coords(self.roi_rect);sx,sy=self.roi_scale
        w,h=self.sample.shape[1],self.sample.shape[0]
        # Store normalized ROI based on displayed sample. Reference ROI is mapped proportionally.
        self.roi=(max(0,min(1,x1/sx/w)),max(0,min(1,y1/sy/h)),max(0,min(1,x2/sx/w)),max(0,min(1,y2/sy/h)))
        self.roi_window.destroy();self.status.set("MICRO-PRINT ROI SELECTED  •  Run inspection to analyze this area")
    def clear_roi(self):self.roi=None;self.status.set("ROI CLEARED  •  Full image inspection selected")

    def run_inspection(self):
        if self.reference is None or self.sample is None:
            messagebox.showwarning("Images required","Load a trusted reference and a package sample first.");return
        try:
            r=inspect(self.reference,self.sample,self.threshold.get(),self.blur.get(),self.roi,self.align.get())
            self.result=r
            for label,value in zip(self.metric_labels,[f"{r['score']:.1f}%",f"{r['changed']:.2f}%",f"{r['edge_pct']:.2f}%",f"{r['sharp_ratio']:.0f}%"]):label.configure(text=value)
            for key in ["reference","sample","overlay","heatmap"]:self._show(key,r[key])
            if r["score"]>=94 and r["changed"]<4:status="LOW DIFFERENCE — no major visual deviation detected"
            elif r["score"]>=82 and r["changed"]<14:status="REVIEW REQUIRED — moderate print differences detected"
            else:status="HIGH DIFFERENCE — manual verification strongly recommended"
            self.finding.set(f"{status}  |  {r['alignment']}  |  {len(r['regions'])} highlighted regions  |  {r['width']} × {r['height']} px ROI. This is a visual screening result, not proof of authenticity.")
            self.status.set("INSPECTION COMPLETE  •  Results saved to local history")
            self._save_history(r,status);self.refresh_history();self.nb.select(self.dashboard)
        except Exception as e:messagebox.showerror("Inspection error",str(e))

    def _save_history(self,r,status):
        with sqlite3.connect(DB_PATH) as con:
            con.execute("INSERT INTO inspections(created_at,reference,sample,band,score,changed,edge_pct,status) VALUES(?,?,?,?,?,?,?,?)",
                (dt.datetime.now().isoformat(timespec="seconds"),self.reference_path,self.sample_path,self.band.get(),r["score"],r["changed"],r["edge_pct"],status))

    def refresh_history(self):
        if not hasattr(self,"history_tree"):return
        for item in self.history_tree.get_children():self.history_tree.delete(item)
        with sqlite3.connect(DB_PATH) as con:
            rows=con.execute("SELECT created_at,sample,band,score,changed,status FROM inspections ORDER BY id DESC LIMIT 500").fetchall()
        for row in rows:self.history_tree.insert("","end",values=(row[0],Path(row[1]).name if row[1] else "",row[2],f"{row[3]:.1f}%",f"{row[4]:.2f}%",row[5]))

    def batch_inspection(self):
        if self.reference is None:
            messagebox.showwarning("Reference required","Load a trusted reference image first.");return
        folder=filedialog.askdirectory(title="Select folder containing package sample images")
        if not folder:return
        paths=[p for p in Path(folder).iterdir() if p.is_file() and p.suffix.lower() in IMG_EXT and str(p)!=self.reference_path]
        if not paths:messagebox.showinfo("No images","No supported image files found.");return
        for item in self.batch_tree.get_children():self.batch_tree.delete(item)
        self.batch_rows=[]
        for p in paths:
            try:
                r=inspect(self.reference,read_image(p),self.threshold.get(),self.blur.get(),None,self.align.get())
                flag="LOW DIFFERENCE" if r["score"]>=94 and r["changed"]<4 else ("REVIEW" if r["score"]>=82 and r["changed"]<14 else "HIGH DIFFERENCE — REVIEW")
                row={"sample":str(p),"similarity_pct":round(r["score"],2),"changed_area_pct":round(r["changed"],2),"edge_mismatch_pct":round(r["edge_pct"],2),"status":flag}
                self.batch_rows.append(row);self.batch_tree.insert("","end",values=(p.name,f"{r['score']:.2f}",f"{r['changed']:.2f}",f"{r['edge_pct']:.2f}",flag))
                self._save_history(r,flag)
            except Exception as e:self.batch_tree.insert("","end",values=(p.name,"ERROR","—","—",str(e)[:80]))
        self.refresh_history();self.nb.select(self.batch_tab);self.status.set(f"BATCH COMPLETE  •  {len(self.batch_rows)} image(s) inspected")

    def export_report(self):
        if self.result is None:messagebox.showinfo("No result","Run an inspection first.");return
        path=filedialog.asksaveasfilename(title="Save inspection report",defaultextension=".json",initialfile="pharmaprint_inspection_report.json",filetypes=[("JSON","*.json"),("CSV","*.csv"),("Text","*.txt")])
        if not path:return
        r=self.result
        data={"application":APP_TITLE,"generated_at":dt.datetime.now().isoformat(timespec="seconds"),"reference_image":self.reference_path,
              "sample_image":self.sample_path,"band_label":self.band.get(),"roi_normalized":self.roi,"similarity_pct":round(r["score"],3),
              "changed_area_pct":round(r["changed"],3),"edge_mismatch_pct":round(r["edge_pct"],3),"reference_sharpness":round(r["sharp_ref"],3),
              "sample_sharpness":round(r["sharp_sample"],3),"sharpness_ratio_pct":round(r["sharp_ratio"],3),"alignment":r["alignment"],
              "feature_matches":r["matches"],"highlighted_regions":len(r["regions"]),"inspection_size_px":[r["width"],r["height"]],
              "interpretation":"Visual screening only. A difference is a prompt for human review, not proof of counterfeit packaging.",
              "multispectral_note":"UV/NIR analysis requires compatible sensors and separately captured, correctly labelled images. The selected band label does not transform RGB pixels."}
        try:
            ext=Path(path).suffix.lower()
            if ext==".json":Path(path).write_text(json.dumps(data,indent=2),encoding="utf-8")
            elif ext==".csv":
                with open(path,"w",newline="",encoding="utf-8-sig") as f:
                    w=csv.writer(f);w.writerow(["Metric","Value"]);w.writerows(data.items())
            else:Path(path).write_text("PHARMAPRINT INSPECTOR REPORT\n"+"="*38+"\n"+"\n".join(f"{k}: {v}" for k,v in data.items()),encoding="utf-8")
            overlay_path=str(Path(path).with_name(Path(path).stem+"_overlay.png"));save_image(overlay_path,r["overlay"])
            with sqlite3.connect(DB_PATH) as con:con.execute("UPDATE inspections SET report_path=? WHERE id=(SELECT MAX(id) FROM inspections)",(path,))
            messagebox.showinfo("Export complete",f"Report saved:\n{path}\n\nAnnotated ROI saved:\n{overlay_path}")
        except Exception as e:messagebox.showerror("Export failed",str(e))

    def export_batch(self):
        if not self.batch_rows:messagebox.showinfo("No batch results","Run a batch inspection first.");return
        path=filedialog.asksaveasfilename(title="Save batch CSV",defaultextension=".csv",initialfile="pharmaprint_batch_report.csv",filetypes=[("CSV","*.csv")])
        if path:
            try:
                with open(path,"w",newline="",encoding="utf-8-sig") as f:
                    w=csv.DictWriter(f,fieldnames=self.batch_rows[0].keys());w.writeheader();w.writerows(self.batch_rows)
                messagebox.showinfo("Export complete","Batch report saved:\n"+path)
            except Exception as e:messagebox.showerror("Export failed",str(e))


if __name__ == "__main__":
    PharmaPrintApp().mainloop()
