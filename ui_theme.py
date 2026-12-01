"""Shared desktop theme: warm surfaces, readable data, and visible focus states."""
from tkinter import ttk

BACKGROUND = "#F5F3ED"
INK = "#243B33"
ACCENT = "#285E49"
MUTED = "#607168"
SOFT = "#EDF2E7"
BORDER = "#D9E0D8"


def configure_styles(root):
    style = ttk.Style(root)
    style.theme_use("clam")

    sidebar = "#203D35"
    canvas = "#F5F3ED"
    ink = "#243B33"
    accent = "#285E49"
    muted = "#607168"
    border = "#D9E0D8"

    root.configure(background=canvas)
    root.option_add("*TEntry.font", "{Segoe UI} 11")
    root.option_add("*TCombobox.font", "{Segoe UI} 11")
    root.option_add("*TCombobox*Listbox.font", "{Segoe UI} 10")
    style.configure(".", font=("Segoe UI", 11), background="white", foreground=ink)
    style.configure("TButton", padding=(14, 9), background="#F0F2EC", foreground=ink,
                    bordercolor=border, borderwidth=1, relief="flat", focuscolor=accent)
    style.map("TButton", background=[("disabled", "#F2F2EE"), ("active", "#E5EBE2")],
              foreground=[("disabled", "#7E8981")], bordercolor=[("focus", accent)])
    style.configure("Primary.TButton", background=accent, foreground="white",
                    bordercolor=accent, font=("Segoe UI", 10, "bold"))
    style.map("Primary.TButton",
              background=[("disabled", "#E0E9DE"), ("pressed", "#173E2E"), ("active", "#204D3B")],
              foreground=[("disabled", "#627568"), ("!disabled", "white")],
              bordercolor=[("disabled", "#E0E9DE"), ("!disabled", accent)])
    style.configure("Danger.TButton", foreground="#9F3947", background="#FFF0EE", bordercolor="#F0D8D2")
    style.map("Danger.TButton", background=[("disabled", "#F3EFEC"), ("active", "#F9E0DA")],
              foreground=[("disabled", "#8A7D79")])
    for widget in ("TEntry", "TCombobox", "TSpinbox"):
        style.configure(widget, padding=(10, 7), fieldbackground="white", background="white",
                        foreground=ink, bordercolor=border, lightcolor="white", darkcolor="white",
                        arrowcolor=muted, selectbackground=accent, selectforeground="white")
        style.map(widget, bordercolor=[("focus", accent)],
                  fieldbackground=[("disabled", "#F2F2EE"), ("readonly", "white")],
                  foreground=[("disabled", "#7E8981"), ("readonly", ink)])
    style.configure("Treeview", rowheight=38, background="white", fieldbackground="white",
                    foreground=ink, bordercolor=border, borderwidth=0)
    style.configure("Treeview.Heading", background="#EFF2E9", foreground="#516348",
                    font=("Segoe UI", 10, "bold"), padding=(10, 10), relief="flat")
    style.map("Treeview", background=[("selected", "#E0EBDD")], foreground=[("selected", "#214B37")])
    style.map("Treeview.Heading", background=[("active", "#E1E9DA")])
    style.configure("TNotebook", background="white", borderwidth=0)
    style.configure("TNotebook.Tab", padding=(18, 10), background="#F0F2EC", foreground=muted)
    style.map("TNotebook.Tab", background=[("selected", "#E1EBDD")], foreground=[("selected", "#285E49")])
    style.configure("TScrollbar", background="#CFD8CB", troughcolor="#F5F3ED", borderwidth=0,
                    arrowcolor=muted)

    style.configure("Sidebar.TFrame", background=sidebar)
    style.configure(
        "Brand.TLabel", background=sidebar, foreground="white",
        font=("Georgia", 19),
    )
    style.configure("SidebarCaption.TLabel", background=sidebar, foreground="#C5D4C5",
                    font=("Segoe UI", 9))
    style.configure(
        "Nav.TButton", foreground="#DFE8DB", focuscolor="#DED0AA", font=("Segoe UI", 11),
        padding=(12, 12), anchor="w", background=sidebar, borderwidth=0,
    )
    style.map(
        "Nav.TButton",
        foreground=[("selected", "white"), ("active", "white")],
        background=[("selected", accent), ("active", "#304E43")],
    )

    style.configure("Page.TFrame", background=canvas)
    style.configure(
        "Heading.TLabel", background=canvas, foreground=ink,
        font=("Georgia", 28),
    )
    style.configure("PageSubtitle.TLabel", background=canvas, foreground=muted)
    # Custom stretched PhotoImage elements hang this Windows Tk renderer when mapped.
    style.configure("Wallet.TFrame",background="#285E49")
    style.configure("WalletCaption.TLabel",background="#285E49",foreground="#E3EDDC",font=("Segoe UI",10))
    style.configure("WalletAmount.TLabel",background="#285E49",foreground="white",font=("Segoe UI",30,"bold"))
    style.configure("IncomeCredit.TLabel",background="white",foreground="#285E49",font=("Segoe UI",12,"bold"))
    style.configure("RatingStars.TLabel",background="white",foreground="#956100",font=("Segoe UI",30))
    style.configure("Card.TFrame", background="white", bordercolor=border,
                    borderwidth=1, relief="solid")
    style.configure("Fields.TFrame", background="white")
    style.configure("Field.TLabel", background="white", foreground=ink)
    style.configure("Muted.TLabel", background="white", foreground=muted)
    style.configure("Message.TLabel", background="white", foreground=muted)
    style.configure("Error.TLabel", background="white", foreground="#9F3947")
    style.configure("Summary.TLabel", background="#EDF2E7", foreground="#30513A", padding=(16, 12))
    style.configure("Info.TLabel", background="white", foreground=accent)
    style.configure(
        "CardTitle.TLabel", background="white", foreground=ink,
        font=("Segoe UI", 14, "bold"),
    )

    style.configure("Eyebrow.TLabel",background=canvas,foreground=accent,font=("Segoe UI",9,"bold"))
    style.configure("BrandMark.TLabel",background=sidebar,foreground="#E4D4AC",font=("Georgia",36))
    style.configure("LoginTitle.TLabel",background="white",foreground=ink,font=("Georgia",22))
    style.configure("Step.TLabel",background="white",foreground=accent,font=("Segoe UI",9,"bold"))
    style.configure("Badge.TLabel",background="#EDF2E7",foreground="#30513A",padding=(10,5),font=("Segoe UI",10,"bold"))
