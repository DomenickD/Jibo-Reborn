"""User-defined replies, stored only on this PC. No learned code or actions."""
import re
import sqlite3
import unicodedata
from pathlib import Path
from contextlib import closing
import tkinter as tk
from tkinter import messagebox

DB = Path(__file__).resolve().parents[2] / 'work' / 'taught-replies.sqlite'


def key(phrase):
    s = unicodedata.normalize('NFKC', phrase).casefold()
    return ' '.join(re.findall(r'\w+', s.replace("'", "").replace("’", "")))


def records(query, *args):
    with closing(sqlite3.connect(DB, timeout=2)) as con, con:
        con.execute('CREATE TABLE IF NOT EXISTS replies(id TEXT PRIMARY KEY, phrase TEXT, reply TEXT, display INTEGER)')
        return con.execute(query, args).fetchall()


def lookup(phrase, optical=False):
    if not DB.exists():
        return None
    rows = records('SELECT reply FROM replies WHERE id=? AND (display=1 OR ?=0)', key(phrase), int(optical))
    return rows[0][0] if rows else None


def save(phrase, reply, display=False):
    phrase, reply = phrase.strip(), reply.strip()
    if not key(phrase) or not reply or len(phrase)>120 or len(reply)>132:
        raise ValueError('Enter a phrase of up to 120 characters and a reply of up to 132.')
    if display and not re.fullmatch(r"[a-zA-Z0-9 .,!?'-]+", reply):
        raise ValueError('For the voice display, use plain English letters, numbers and simple punctuation.')
    records('INSERT OR REPLACE INTO replies VALUES (?,?,?,?)', key(phrase), phrase, reply, int(display))


def editor(parent=None):
    win = tk.Toplevel(parent) if parent else tk.Tk()
    win.title('Jibo Reborn   /   Teach a reply')
    bg, fg, mint, card = '#0b1724', '#f1f8fc', '#76e8c4', '#1c3549'
    win.configure(bg=bg, padx=22, pady=18)
    win.minsize(550, 500)
    def label(text, size=10, color=fg):
        w=tk.Label(win, text=text, font=('Segoe UI',size), bg=bg, fg=color, anchor='w', justify='left')
        w.pack(fill='x', pady=3)
        return w
    def field(title):
        label(title, 11, mint)
        w=tk.Entry(win, font=('Segoe UI',12), bg=card, fg=fg, insertbackground=fg, relief='flat', width=52)
        w.pack(fill='x',ipady=6)
        return w
    label('Teach a reply', 18)
    label('Use the same words when you ask. Other questions go to your usual AI.')
    phrase=field('When I say')
    reply=field('Reply with')
    optical=tk.BooleanVar(win, False)
    tk.Checkbutton(win,text='Also allow this reply on the QR voice display',variable=optical,
        bg=bg,fg=fg,activeforeground=mint,activebackground=bg,selectcolor=card,
        font=('Segoe UI',10)).pack(anchor='w',pady=6)
    bar=tk.Frame(win,bg=bg)
    bar.pack(fill='x', pady=4)
    status=label('Example: Where are my keys?   /   Check the blue bowl.', 10, mint)
    label('Saved on this PC  •  Select a phrase to edit it')
    items=tk.Listbox(win,height=6,font=('Segoe UI',11),bg=card,fg=fg,relief='flat',exportselection=False)
    items.pack(fill='both',expand=True)
    label('Anyone using this PC can hear replies. Keep private information out of them.',9)
    rows=[]
    def refresh():
        rows[:]=records('SELECT phrase,reply,display FROM replies ORDER BY id')
        items.delete(0,'end')
        for name,_,_ in rows: items.insert('end',name)
    def clear():
        for w in (phrase,reply): w.delete(0,'end')
        items.selection_clear(0,'end')
        optical.set(False)
        phrase.focus_set()
    def load(event):
        if items.curselection():
            name,answer,allowed=rows[items.curselection()[0]]
            for w,s in ((phrase,name),(reply,answer)):
                w.delete(0,'end');w.insert(0,s)
            optical.set(bool(allowed))
            status.config(text='Changing the phrase creates a separate entry.')
    def change(remove=False):
        name=phrase.get().strip()
        try:
            existing=lookup(name)
            if remove and not existing:
                status.config(text='Select a saved phrase first.')
                return
            if existing and not messagebox.askyesno('Teach a reply',
                    ('Forget' if remove else 'Replace')+' the reply for “'+name+'”?',parent=win): return
            if remove:
                records('DELETE FROM replies WHERE id=?',key(name))
            else:
                save(name,reply.get(),optical.get())
            refresh();clear()
            status.config(text='Reply removed.' if remove else 'Saved. Try that phrase in the conversation simulator.')
        except (ValueError, sqlite3.Error) as e:
            messagebox.showerror('Could not update replies',str(e),parent=win)
    for text,fn in [('Save reply',change),('New phrase',clear),('Forget reply',lambda: change(True))]:
        tk.Button(bar,text=text,command=fn,relief='flat',bg=mint if text=='Save reply' else card,
            fg=bg if text=='Save reply' else fg,padx=12,pady=5,font=('Segoe UI',10,'bold')).pack(side='left',padx=(0,8))
    items.bind('<<ListboxSelect>>',load)
    refresh();clear()
    if not parent: win.mainloop()
    return win


if __name__ == '__main__':
    editor()
