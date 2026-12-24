"use strict";
/* ================================================================ Tiện ích */
const NS = "http://www.w3.org/2000/svg";
const $ = (s, g = document) => g.querySelector(s),
  $$ = (s, g = document) => [...g.querySelectorAll(s)];
const so = (x, le = 0) => Number(x).toLocaleString("vi-VN", { minimumFractionDigits: le, maximumFractionDigits: le });
const thuong = (s) => s[0].toLowerCase() + s.slice(1);
const kep = (x, a, b) => Math.max(a, Math.min(b, x));
const datChu = (e, chu) => {
  if (e.textContent !== chu) e.textContent = chu;
};
const nghi = (ms) => new Promise((r) => setTimeout(r, ms));
const phutChu = (p) => (p < 60 ? `${so(p)} phút` : `${Math.floor(p / 60)} giờ ${so(p % 60)} phút`);

// Nội dung do tiến trình khác gửi tới luôn đi qua đây dưới dạng văn bản, không bao giờ là HTML.
function tao(the, thuocTinh = {}, ...con) {
  const e = document.createElement(the);
  for (const [k, v] of Object.entries(thuocTinh)) {
    if (k.startsWith("on")) e[k] = v;
    else if (v === true) e.setAttribute(k, "");
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  e.append(...con.filter((c) => c != null));
  return e;
}
function bt(ten, lop = "") {
  const s = document.createElementNS(NS, "svg"),
    u = document.createElementNS(NS, "use");
  s.setAttribute("class", "bt " + lop);
  u.setAttribute("href", "#i-" + ten);
  s.append(u);
  return s;
}
// Trình duyệt có thể chặn localStorage, khi đó chỉ mất phần ghi nhớ tùy chọn.
const nho = {
  lay(k) {
    try {
      return JSON.parse(localStorage.getItem("nhipxe." + k));
    } catch {
      return null;
    }
  },
  dat(k, v) {
    try {
      localStorage.setItem("nhipxe." + k, JSON.stringify(v));
    } catch {
      /* bỏ qua */
    }
  },
};

const MAU_XE = ["#43d3bd", "#f2c14e", "#86bff2", "#f29bb2", "#b9d96a", "#ff9f76", "#8fd8e8", "#d9c79c", "#c3cbea"];
const mauXe = (ma) => MAU_XE[(Number(ma.slice(2)) - 1) % MAU_XE.length];
const BT_VIEC = { thay_lop: "lop", lam_mat: "nhiet", tiep_xang: "xang", bao_duong: "bao-duong", thay_dau: "dau" };
const BT_SU_CO = { xi_lop: "lop", qua_nhiet: "nhiet", het_xang: "xang" };
const DON_VI = {
  "cuu-ho": {
    goi: "Cứu hộ",
    bt: "cuu-ho",
    mau: "cam",
    mauCss: "var(--cam)",
    ranh: (n) => `${n} đội rảnh`,
    ban: (n, t) => `${n}/${t} đội đang làm`,
    kin: "Cả hai đội đều đang bận",
  },
  xuong: {
    goi: "Xưởng",
    bt: "xuong",
    mau: "lam",
    mauCss: "var(--lam)",
    ranh: (n) => `${n} khoang trống`,
    ban: (n, t) => `${n}/${t} khoang có xe`,
    kin: "Cả hai khoang đều có xe",
  },
};

let DM = null; // danh mục không đổi: việc, đơn vị, sự cố, mốc giờ
let S = null; // ảnh chụp mới nhất từ bảng điều khiển
let tt = null; // phần do trung tâm báo, giữ lại lần cuối khi trung tâm tắt
let dangDung = false;
const the = new Map(); // mã xe -> TheXe

const xeTheoMa = (ma) => S.doi_xe.find((x) => x.ma === ma);
const soLieu = (ma) => tt?.xe.find((x) => x.ma_xe === ma);
const dangChay = (ten) => !!S.tien_trinh[ten]?.chay;
const ten = (t) => (t === "trung-tam" ? "Trung tâm" : DM.don_vi[t]?.ten || xeTheoMa(t)?.ten || t);
const phieuMo = (ma) => tt?.phieu.find((p) => p.ma_xe === ma && !["xong", "da_huy"].includes(p.trang_thai));
const phutMoPhong = (luc) => 360 + ((luc - DM.goc) * DM.he_so) / 60;
const gio = (luc) => {
  const p = Math.floor(phutMoPhong(luc)) % 1440;
  return `${String(Math.floor(p / 60)).padStart(2, "0")}:${String(p % 60).padStart(2, "0")}`;
};

const loaiXe = (ma) => DM.loai_xe[xeTheoMa(ma)?.loai || "con"];
const tenSuCo = (ma, s) => (s === "het_xang" ? "Hết " + thuong(loaiXe(ma).nhien_lieu) : DM.su_co[s]);
const sapBaoDuong = (ma, x) => x.con_bao_duong < DM.sap_bao_duong * loaiXe(ma).bao_duong;

/* ================================================================ Gửi lệnh */
async function lenh(viec, du = {}) {
  let r;
  try {
    r = await fetch("/lenh", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ viec, ...du }),
    });
  } catch {
    throw new Error("Không liên lạc được với ứng dụng. Hãy mở lại Nhịp Xe.");
  }
  const kq = await r.json();
  if (!r.ok) throw new Error(kq.loi);
  return kq;
}
// Khóa nút trong lúc chờ. Lỗi thì báo ra và trả về null.
async function voiNut(nut, viec, baoLoi = (chu) => bao(chu, { loai: "do", hinh: "canh-bao", lau: 7 })) {
  nut?.setAttribute("aria-busy", "true");
  try {
    return await viec();
  } catch (e) {
    baoLoi(e.message);
    return null;
  } finally {
    nut?.removeAttribute("aria-busy");
  }
}

/* ================================================================ Hiệu ứng chung */
let hieuUng = nho.lay("hieu-ung") ?? !matchMedia("(prefers-reduced-motion: reduce)").matches;
function datHieuUng(bat) {
  hieuUng = bat;
  nho.dat("hieu-ung", bat);
  document.body.classList.toggle("yen", !bat);
}
// Vòng sóng lan từ chỗ bấm.
document.addEventListener("pointerdown", (e) => {
  const nut = e.target.closest?.(".nut:not(:disabled)");
  if (!nut || !hieuUng) return;
  const r = nut.getBoundingClientRect();
  const s = tao("span", { class: "gon-song", style: `left:${e.clientX - r.left}px;top:${e.clientY - r.top}px` });
  s.onanimationend = () => s.remove();
  nut.append(s);
});

/* ---------- Thông báo nổi */
function bao(chu, { loai = "", hinh = "xong", lau = 5, nut } = {}) {
  const hop = $("#thong-bao");
  while (hop.children.length > 2) hop.firstChild.remove();
  const e = tao("div", { class: "tb " + loai, style: `--lau:${lau}s` }, bt(hinh), tao("p", {}, chu));
  const dong = async () => {
    clearTimeout(hen);
    if (hieuUng && e.isConnected)
      await e
        .animate([{}, { transform: "translateX(110%)", opacity: 0 }], { duration: 220, easing: "ease-in" })
        .finished.catch(() => {});
    e.remove();
  };
  e.append(tao("button", { class: "nut-tron", "aria-label": "Đóng thông báo", onclick: dong }, bt("dong")));
  if (nut)
    e.append(
      tao(
        "button",
        {
          class: "nut nho",
          "data-mau": nut.mau,
          onclick: (ev) => {
            nut.lam(ev.currentTarget);
            dong();
          },
        },
        bt(nut.hinh),
        nut.chu,
      ),
    );
  let hen = setTimeout(dong, lau * 1000),
    con = lau * 1000,
    dau = performance.now();
  e.onpointerenter = () => {
    clearTimeout(hen);
    con -= performance.now() - dau;
  };
  e.onpointerleave = () => {
    dau = performance.now();
    hen = setTimeout(dong, Math.max(800, con));
  };
  hop.append(e);
  if (hieuUng)
    e.animate(
      [
        { transform: "translateX(110%)", opacity: 0 },
        { transform: "translateX(-3%)", opacity: 1, offset: 0.7 },
        { transform: "none" },
      ],
      { duration: 380, easing: "ease-out" },
    );
}

/* ---------- Hộp thoại: phóng ra từ nút vừa bấm, thu về đúng chỗ đó khi đóng */
function khungTuNut(hop, goc) {
  const a = hop.getBoundingClientRect(),
    b = goc?.isConnected && goc.getBoundingClientRect();
  if (!b || !b.width) return "translateY(30px) scale(.9)";
  return `translate(${b.left + b.width / 2 - a.left - a.width / 2}px,${b.top + b.height / 2 - a.top - a.height / 2}px) scale(${kep(b.width / a.width, 0.06, 0.9)})`;
}
function moHop(hop, goc) {
  if (hop.open) return;
  hop.goc = goc;
  const loi = $(".loi", hop);
  if (loi) loi.textContent = "";
  hop.showModal();
  hop.scrollTop = 0;
  if (!hieuUng) return;
  hop.animate(
    [
      { transform: khungTuNut(hop, goc), opacity: 0 },
      { opacity: 1, offset: 0.4 },
      { transform: "none", opacity: 1 },
    ],
    { duration: 400, easing: "cubic-bezier(.2,.9,.25,1.1)" },
  );
  hop.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 280, pseudoElement: "::backdrop" });
  $$("form > *", hop).forEach((e, i) =>
    e.animate(
      [
        { transform: "translateY(16px)", opacity: 0 },
        { transform: "none", opacity: 1 },
      ],
      { duration: 300, delay: 110 + i * 38, easing: "ease-out", fill: "backwards" },
    ),
  );
}
async function dongHop(hop) {
  if (!hop.open || hop.dangDong) return;
  hop.dangDong = true;
  if (hieuUng) {
    hop.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 220, pseudoElement: "::backdrop", fill: "forwards" });
    await hop
      .animate(
        [
          { transform: "none", opacity: 1 },
          { opacity: 0.7, offset: 0.6 },
          { transform: khungTuNut(hop, hop.goc), opacity: 0 },
        ],
        { duration: 240, easing: "cubic-bezier(.5,0,.8,.4)", fill: "forwards" },
      )
      .finished.catch(() => {});
  }
  hop.close();
  hop.dangDong = false;
  hop.getAnimations({ subtree: true }).forEach((a) => {
    if (!(a instanceof CSSAnimation) && !(a instanceof CSSTransition)) a.cancel();
  });
}
function rung(hop) {
  if (hieuUng)
    hop.animate(
      [0, -9, 8, -5, 3, 0].map((x) => ({ transform: `translateX(${x}px)` })),
      { duration: 340 },
    );
}
function loiHop(hop) {
  return (chu) => {
    $(".loi", hop).textContent = chu;
    rung(hop);
  };
}
for (const hop of $$("dialog")) {
  let tuNen = false;
  hop.addEventListener("cancel", (e) => {
    e.preventDefault();
    dongHop(hop);
  });
  hop.addEventListener("pointerdown", (e) => {
    tuNen = e.target === hop;
  });
  hop.addEventListener("click", (e) => {
    if ((e.target === hop && tuNen) || e.target.closest("[data-dong]")) dongHop(hop);
  });
  $("form", hop).addEventListener("submit", (e) => {
    e.preventDefault();
    hop.khiGui?.($(".xac-nhan", hop));
  });
}
function goiY(khung, ds, chon) {
  khung.replaceChildren(
    ...ds.map((c) => tao("button", { type: "button", onclick: () => chon(c) }, String(c.chu ?? c))),
  );
}

/* ---------- Bảng chọn nhỏ */
const menu = $("#menu");
menu.addEventListener("toggle", (e) => {
  if (e.newState === "closed") menu.dongLuc = performance.now();
});
menu.addEventListener("keydown", (e) => {
  const ds = $$("button:not(:disabled)", menu),
    i = ds.indexOf(document.activeElement);
  if (e.key === "ArrowDown") ds[(i + 1) % ds.length].focus();
  else if (e.key === "ArrowUp") ds.at(i - 1).focus();
  else return;
  e.preventDefault();
});
function moMenu(nut, muc) {
  if (menu.nut === nut && performance.now() - (menu.dongLuc ?? -1e4) < 250) return; // vừa đóng do bấm lại chính nút đó
  menu.nut = nut;
  menu.replaceChildren(
    ...muc.map((m) =>
      typeof m === "string"
        ? tao("p", {}, m)
        : tao(
            "button",
            {
              type: "button",
              role: "menuitem",
              class: m.nguy ? "nguy" : "",
              disabled: !!m.khoa,
              onclick: () => {
                menu.hidePopover();
                m.lam(nut);
              },
            },
            bt(m.hinh),
            m.chu,
          ),
    ),
  );
  menu.showPopover();
  const a = nut.getBoundingClientRect(),
    x = kep(a.right - menu.offsetWidth, 10, innerWidth - menu.offsetWidth - 10);
  const xuong = a.bottom + 8 + menu.offsetHeight < innerHeight - 8;
  menu.style.left = x + "px";
  menu.style.top = (xuong ? a.bottom + 8 : a.top - menu.offsetHeight - 8) + "px";
  menu.style.setProperty("--gx", a.left + a.width / 2 - x + "px");
  $("button:not(:disabled)", menu)?.focus();
}

/* ================================================================ Bảng co giãn */
const CO = {
  cot: {
    keo: $("#keo-rong"),
    bien: "--cot",
    goc: 340,
    min: 240,
    max: () => innerWidth * 0.62,
    gon: (v) => $(".cot-phai").classList.toggle("gon", v),
  },
  cao: {
    keo: $("#keo-cao"),
    bien: "--cao",
    goc: Math.round(kep(innerHeight * 0.25, 165, 230)),
    min: 140,
    max: () => innerHeight * 0.8,
    gon: (v) => {
      $("#so-do").classList.toggle("thu-gon", v);
      $("#n-gon").setAttribute("aria-expanded", !v);
      datChu($("#n-gon span"), v ? "Mở rộng" : "Thu gọn");
    },
  },
};
function datKichThuoc(k, v, luu = true) {
  const c = CO[k],
    gon = v < c.min * 0.6; // kéo hẳn về phía mép thì thu gọn
  if (!gon) {
    c.v = Math.round(kep(v, c.min, c.max()));
    document.documentElement.style.setProperty(c.bien, c.v + "px");
  } else if (k === "cot") document.documentElement.style.setProperty(c.bien, "0px");
  c.daGon = gon;
  c.gon(gon);
  c.keo.setAttribute("aria-valuemin", c.min);
  c.keo.setAttribute("aria-valuemax", Math.round(c.max()));
  c.keo.setAttribute("aria-valuenow", gon ? 0 : c.v);
  if (luu) nho.dat(k, gon ? 0 : c.v);
}
const moLai = (k) => datKichThuoc(k, CO[k].v || CO[k].goc);
for (const [k, c] of Object.entries(CO)) {
  c.v = c.goc;
  datKichThuoc(k, nho.lay(k) ?? c.goc, false);
  let dau = null;
  const doc = k === "cot";
  c.keo.addEventListener("pointerdown", (e) => {
    dau = { p: doc ? e.clientX : e.clientY, v: c.daGon ? 0 : c.v };
    c.keo.setPointerCapture(e.pointerId);
    c.keo.classList.add("dang-keo");
    document.body.classList.add("dang-keo");
  });
  c.keo.addEventListener("pointermove", (e) => {
    if (dau) datKichThuoc(k, dau.v + (doc ? dau.p - e.clientX : e.clientY - dau.p));
  });
  for (const sk of ["pointerup", "pointercancel"])
    c.keo.addEventListener(sk, () => {
      dau = null;
      c.keo.classList.remove("dang-keo");
      document.body.classList.remove("dang-keo");
    });
  c.keo.addEventListener("dblclick", () => datKichThuoc(k, c.goc));
  c.keo.addEventListener("keydown", (e) => {
    const them = { ArrowLeft: doc && 24, ArrowRight: doc && -24, ArrowUp: !doc && -24, ArrowDown: !doc && 24 }[e.key];
    if (them) {
      datKichThuoc(k, Math.max(c.min, (c.daGon ? c.min : c.v) + them));
      e.preventDefault();
    }
  });
}
$("#n-gon").onclick = () => (CO.cao.daGon ? moLai("cao") : datKichThuoc("cao", 0));
function datGhim(v) {
  $("#so-do").classList.toggle("ghim", v);
  $("#n-ghim").setAttribute("aria-pressed", v);
  datChu($("#n-ghim span"), v ? "Đang ghim" : "Ghim");
  nho.dat("ghim", v);
}
$("#n-ghim").onclick = () => datGhim($("#n-ghim").getAttribute("aria-pressed") !== "true");
datGhim(nho.lay("ghim") ?? false);

/* ================================================================ Bảng trung tâm: đường đi của từng tin */
const banDo = $("#ban-do"),
  duongDay = $("#duong-day"),
  lopTin = $("#lop-tin"),
  giua = $("#tram-giua");
const nutXe = new Map(),
  nutNhan = new Map(),
  dayXe = new Map();
let vt = null; // vị trí các đầu mối trên sơ đồ

function doViTri() {
  if (!nutNhan.size || !banDo.clientHeight) return;
  const g = banDo.getBoundingClientRect(),
    o = (e) => {
      const b = e.getBoundingClientRect();
      return { trai: b.left - g.left, phai: b.right - g.left, y: (b.top + b.bottom) / 2 - g.top };
    };
  const h = Object.fromEntries($$(".hang").map((e) => [e.dataset.hang, o(e)])),
    khung = o(giua);
  vt = { nut: {}, trai: {}, phai: {} };
  for (const k in h) {
    vt.trai[k] = { x: khung.trai, y: h[k].y };
    vt.phai[k] = { x: khung.phai, y: h[k].y };
  }
  nutXe.forEach((e, ma) => {
    const b = o(e);
    vt.nut[ma] = { x: b.phai, y: b.y };
  });
  nutNhan.forEach((e, t) => {
    const b = o(e);
    vt.nut[t] = { x: b.trai, y: b.y };
  });
  const net = (a, b) => {
    const p = document.createElementNS(NS, "path");
    p.setAttribute("d", cong(a, b));
    return p;
  };
  dayXe.clear();
  nutXe.forEach((_, ma) => dayXe.set(ma, net(vt.nut[ma], vt.trai.luong)));
  duongDay.replaceChildren(...[...nutNhan.keys()].map((t) => net(vt.phai.broker, vt.nut[t])), ...dayXe.values());
}
const cong = (a, b) => {
  const m = (a.x + b.x) / 2;
  return `M${a.x.toFixed(1)} ${a.y.toFixed(1)}C${m} ${a.y.toFixed(1)} ${m} ${b.y.toFixed(1)} ${b.x.toFixed(1)} ${b.y.toFixed(1)}`;
};
new ResizeObserver(() => {
  doViTri();
  if (S) veDay();
}).observe(banDo);

function nhapNhay(hang) {
  if (!hieuUng) return;
  const e = $(`.hang[data-hang=${hang}]`, giua);
  e.classList.remove("nhan");
  void e.offsetWidth;
  e.classList.add("nhan");
}
async function bay(hinh, a, b, { ms = 750, mat = false } = {}) {
  // mat: tin rơi mất giữa đường.
  if (!hieuUng || document.hidden || !a || !b || CO.cao.daGon) return;
  const e = tao("i", { class: "hinh h-" + hinh, style: `offset-path:path("${cong(a, b)}")` });
  lopTin.append(e);
  const kh = mat
    ? [
        { offsetDistance: "0%", opacity: 1 },
        { offsetDistance: "46%", opacity: 1, offset: 0.6 },
        { offsetDistance: "52%", transform: "translateY(22px) scale(.5)", opacity: 0 },
      ]
    : [{ offsetDistance: "0%" }, { offsetDistance: "100%" }];
  await e
    .animate(kh, { duration: ms, easing: mat ? "linear" : "cubic-bezier(.4,0,.3,1)", fill: "both" })
    .finished.catch(() => {});
  e.remove();
}
function noi(coChe, cau) {
  $("#dien-ra").replaceChildren(tao("b", {}, coChe), cau);
  $("#dien-ra").title = cau;
}
// Từ một bên tới trung tâm hoặc ngược lại. Tin của chính trung tâm thì đi thẳng từ khung giữa.
const phia = (t, hang) => (t in DM.don_vi ? vt.phai[hang] : vt.trai[hang]);
const dieuKien = () => vt && !CO.cao.daGon;

const PHAT = {
  async udp(e) {
    await bay("udp", vt.nut[e.tu], vt.trai.udp);
    nhapNhay("udp");
  },
  udp_mat: (e) => bay("udp", vt.nut[e.tu], vt.trai.udp, { mat: true }),
  async tcp(e) {
    noi("TCP", `${ten(e.tu)}: ${thuong(e.mo_ta)}. Trung tâm lưu xong mới trả lời xác nhận.`);
    await bay("tcp", vt.nut[e.tu], vt.trai.tcp);
    nhapNhay("tcp");
    await bay("ok", vt.trai.tcp, vt.nut[e.tu]);
  },
  async rpc(e) {
    if (e.ham === "thoi_gian_du_kien") noi("RPC", `${ten(e.tu)} nhờ trung tâm tính chuyến đi rồi chờ kết quả.`);
    await bay("rpc", vt.nut[e.tu], vt.trai.rpc);
    nhapNhay("rpc");
    await nghi(120);
    await bay("rpc", vt.trai.rpc, vt.nut[e.tu]);
  },
  async tam_thoi(e) {
    noi(
      "Tin tạm thời",
      e.da_giao
        ? `${ten(e.tu)} nhắn ${thuong(ten(e.den))}, bên nhận đang mở máy nên có ngay.`
        : `${ten(e.den)} đang tắt nên tin bị bỏ, không gửi lại.`,
    );
    if (e.tu !== "trung-tam") await bay("tam_thoi", vt.nut[e.tu], phia(e.tu, "broker"));
    nhapNhay("broker");
    if (e.den !== "trung-tam") await bay("tam_thoi", phia(e.den, "broker"), vt.nut[e.den], { mat: !e.da_giao });
  },
  async ben_vung(e) {
    noi(
      "Tin bền vững",
      e.online
        ? `Lưu lại rồi giao cho ${thuong(ten(e.den))}.`
        : `${ten(e.den)} đang tắt. Tin được giữ ở trung tâm, chờ họ mở máy.`,
    );
    if (e.tu !== "trung-tam") await bay("ben_vung", vt.nut[e.tu], phia(e.tu, "broker"));
    nhapNhay("broker");
  },
  async pubsub(e) {
    if (e.topic.startsWith("canhbao/")) noi("Cảnh báo", `${ten(e.tu)} phát cảnh báo tới mọi bên đã đăng ký theo dõi.`);
    else noi("Tiến độ", `${ten(e.tu)} báo tiến độ, trung tâm và ${ten(e.xe)} cùng nhận.`);
    await bay("pubsub", vt.nut[e.tu], phia(e.tu, "broker"));
    nhapNhay("broker");
  },
  async giao(e) {
    if (e.den !== "trung-tam")
      await bay(e.loai === "pubsub" ? "pubsub" : "ben_vung", phia(e.den, "broker"), vt.nut[e.den]);
  },
};
let phienSk = null,
  daXem = 0,
  lucUdp = 0;
function phatSuKien(sk) {
  const moi = sk.phien === phienSk ? sk.ds.filter((e) => e.id > daXem) : [];
  phienSk = sk.phien;
  daXem = sk.ds.at(-1)?.id || 0;
  if (!dieuKien()) return;
  // Chặng giao phải chờ chặng gửi tới trung tâm bay xong.
  const vuaToi = moi.some((e) => e.kieu === "ben_vung" || e.kieu === "pubsub"),
    dem = {};
  for (const e of moi) {
    const khoa = e.kieu + (e.den || "") + (e.tu || ""),
      tre = (dem[khoa] = (dem[khoa] ?? -1) + 1);
    if (tre < 7)
      setTimeout(
        () => {
          if (dieuKien() && !dangDung) PHAT[e.kieu]?.(e);
        },
        tre * 160 + (e.kieu === "giao" && vuaToi ? 780 : 0),
      );
  }
  const bu = moi.filter((e) => e.kieu === "giao" && e.loai === "ben_vung" && e.den !== "trung-tam");
  if (bu.length && !vuaToi) noi("Tin bền vững", `${ten(bu[0].den)} đã mở máy lại và nhận bù ${bu.length} tin.`);
}

function veBanDo() {
  let doi = !nutNhan.size;
  if (doi)
    for (const [t, d] of Object.entries(DM.don_vi)) {
      const e = tao(
        "button",
        {
          class: "o",
          style: `--mau:${DON_VI[t].mauCss}`,
          title: "Nhắn tin cho " + d.ten,
          onclick: (ev) => moTin(t, ev.currentTarget),
        },
        bt(DON_VI[t].bt),
        tao("b", {}, d.ten),
        tao("i", { hidden: true }),
        tao("span"),
      );
      nutNhan.set(t, e);
      $("#ds-nhan").append(e);
    }
  for (const [ma, e] of nutXe)
    if (!xeTheoMa(ma)) {
      e.remove();
      nutXe.delete(ma);
      doi = true;
    }
  for (const x of S.doi_xe) {
    let e = nutXe.get(x.ma);
    if (!e) {
      const hinh = bt("", "con");
      hinh.setAttribute("style", "fill:currentColor;stroke:none;color:" + mauXe(x.ma));
      hinh.firstChild.setAttribute("href", "#v-" + x.loai);
      e = tao("button", { class: "o", onclick: () => toiThe(x.ma) }, hinh, tao("b"), tao("span"), tao("u"));
      e.onpointerenter = () => the.get(x.ma)?.e.classList.add("sang");
      e.onpointerleave = () => the.get(x.ma)?.e.classList.remove("sang");
      nutXe.set(x.ma, e);
      $("#ds-xe").append(e);
      doi = true;
    }
    datChu($("b", e), x.ten);
    e.title = `${x.ten} (${x.ma})`;
    const t = the.get(x.ma),
      muc = t?.muc;
    e.classList.toggle("tat", muc === "tat");
    e.classList.toggle("bao", muc === "hong");
    datChu(
      $("span", e),
      muc === "tat"
        ? "tắt"
        : muc === "mat"
          ? ""
          : t?.tienDo != null
            ? `${Math.round(t.tienDo * 100)}%`
            : so(soLieu(x.ma)?.toc_do ?? 0) + " km/h",
    );
    $("u", e).style.transform = `scaleX(${t?.tienDo ?? 0})`;
    $("u", e).style.background = t?.phieu?.don_vi === "xuong" ? "var(--lam)" : "";
  }
  const trong = $("#ds-xe .rong");
  if (!S.doi_xe.length && !trong) {
    $("#ds-xe").append(tao("div", { class: "o rong" }, "Chưa có xe"));
  } else if (S.doi_xe.length) trong?.remove();
  for (const [t, e] of nutNhan) {
    const chay = dangChay(t),
      ban = doiBan(t).length,
      tong = DM.don_vi[t].doi.length,
      cho = tt?.tin_cho[t] || 0;
    e.classList.toggle("tat", !chay);
    datChu($("span", e), !chay ? "Đang nghỉ" : ban ? DON_VI[t].ban(ban, tong) : "Đang trực");
    $("i", e).hidden = !cho;
    datChu($("i", e), cho + " chờ");
  }
  giua.classList.toggle("tat", !dangChay("trung-tam"));
  if (doi) doViTri();
  veDay();
}
function veDay() {
  dayXe.forEach((d, ma) => {
    const c = the.get(ma)?.lienLac ? "dong" : "dut";
    d.setAttribute("class", c + (d.sang ? " sang" : ""));
  });
}
function toSang(ma, bat) {
  const d = dayXe.get(ma);
  if (d) d.sang = bat;
  nutXe.get(ma)?.classList.toggle("sang", bat);
  veDay();
}
function toiThe(ma) {
  const e = the.get(ma).e,
    y = e.getBoundingClientRect().top;
  if (y < 66 || y > innerHeight - 320) e.scrollIntoView({ behavior: hieuUng ? "smooth" : "auto", block: "nearest" });
  e.classList.add("sang");
  setTimeout(() => e.classList.remove("sang"), 1500);
}
const doiBan = (t) => (tt?.phieu || []).filter((p) => p.don_vi === t && p.trang_thai === "dang_lam");

/* ================================================================ Thẻ xe */
// Đồng hồ chia vạch theo tốc độ lớn nhất của từng loại xe.
function veDongHo(max) {
  const p = (r, g) =>
    [70 + r * Math.cos((g * Math.PI) / 180), 70 + r * Math.sin((g * Math.PI) / 180)].map((v) => v.toFixed(1)).join(" ");
  const cung = (a, b, mau) =>
    `<path d="M${p(62, a)}A62 62 0 0 1 ${p(62, b)}" fill="none" stroke="${mau}" stroke-width="5"/>`;
  const goc = (v) => 180 + (v / max) * 180,
    buoc = max > 200 ? 60 : max > 140 ? 40 : 20;
  let vach = "";
  for (let v = 0; v <= max; v += buoc) {
    const [x, y] = p(42, goc(v)).split(" ");
    vach += `<path d="M${p(51, goc(v))}L${p(57, goc(v))}" stroke="#a3b8ba" stroke-width="2"/>`;
    if (v && v < max * 0.85)
      vach += `<text x="${x}" y="${Number(y) + 4}" font-size="10.5" fill="#a3b8ba" class="so-vach">${v}</text>`;
  }
  return (
    cung(180, 318, "#2b4146") +
    cung(320, 360, "#8a4a42") +
    vach +
    `<g class="kim"><path d="M20 70 70 67v6z" fill="var(--mau-xe)"/></g><circle cx="70" cy="70" r="6" fill="#e8f1f0"/><text x="70" y="96" font-size="23" font-weight="600"><tspan class="toc">0</tspan><tspan font-size="13" fill="#a3b8ba"> km/h</tspan></text>`
  );
}

/* ---------- Mẫu xe: thân là một hình, bánh là phần tử riêng để quay được */
const HINH_XE = {
  con: { w: 92, h: 33, d: 15, banh: [22, 70], den: 17 },
  suv: { w: 98, h: 41, d: 17, banh: [22.5, 75.5], den: 21 },
  ban_tai: { w: 108, h: 40, d: 17, banh: [23, 85], den: 20 },
  tai: { w: 126, h: 53, d: 17, banh: [16, 35, 105.5], den: 33 },
  khach: { w: 140, h: 49, d: 17, banh: [27.5, 118.5], den: 32 },
  sieu: { w: 106, h: 28, d: 16, banh: [23, 85], den: 15 },
};
function hinh(ten, lop) {
  const s = bt("", lop);
  s.setAttribute("class", lop);
  s.firstChild.setAttribute("href", "#v-" + ten);
  return s;
}
function dungXe(khung, loai) {
  const h = HINH_XE[loai];
  khung.style.setProperty("--w", h.w + "px");
  khung.style.setProperty("--h", h.h + "px");
  khung.style.setProperty("--den", h.den + "px");
  khung.style.setProperty("--xep", -200 / h.w + "deg"); // xẹp lốp sau: xe dài thì nghiêng ít hơn
  khung.replaceChildren(
    tao(
      "div",
      { class: "than-xe" },
      hinh(loai, "vo"),
      ...["den truoc", "den sau", "khoi", "khoi", "khoi"].map((c) => tao("i", { class: c })),
    ),
    ...h.banh.map((x) =>
      tao("i", { class: "banh", style: `left:${x - h.d / 2}px;width:${h.d}px;height:${h.d}px` }, hinh("banh", "")),
    ),
  );
}
const TRANG_THAI = {
  chay: ["ok", "Đang chạy"],
  cho_cuu_ho: ["viec", "Chờ cứu hộ"],
  ve_xuong: ["viec", "Đang về xưởng"],
  duoc_keo: ["viec", "Được kéo về xưởng"],
  dang_sua: ["viec", "Đang sửa"],
  dung: ["hong", "Dừng bên đường"],
};

class TheXe {
  constructor(ma) {
    const e = (this.e = $("#mau-the").content.firstElementChild.cloneNode(true)),
      n = (s, lam) => {
        $(s, e).onclick = (ev) => lam(ev.currentTarget);
      };
    this.ma = ma;
    this.muc = "mat";
    this.tienDo = null;
    this.tocDo = 0;
    this.daQua = 0;
    this.xongLuc = 0;
    e.dataset.ma = ma;
    e.style.setProperty("--mau-xe", mauXe(ma));
    this.loai = xeTheoMa(ma).loai;
    this.hinh = HINH_XE[this.loai];
    const L = (this.L = DM.loai_xe[this.loai]);
    $(".dong-ho", e).innerHTML = veDongHo(L.dong_ho);
    dungXe($(".khung-xe", e), this.loai);
    $(".o-to", e).style.setProperty("--w", this.hinh.w + "px");
    $(".o-to", e).style.setProperty("--h", this.hinh.h + "px");
    $(".o-to", e).style.setProperty("--den", this.hinh.den + "px");
    $(".xe-chay use", e).setAttribute("href", "#v-" + this.loai);
    datChu($(".loai-xe", e), L.ten);
    datChu($(".do-xang span", e), L.nhien_lieu);
    datChu($("[data-tinh-huong=het_xang] span", e), "Hết " + thuong(L.nhien_lieu));
    datChu($(".ma", e), ma);
    e.addEventListener("pointermove", (ev) => {
      const r = e.getBoundingClientRect();
      e.style.setProperty("--mx", ev.clientX - r.left + "px");
      e.style.setProperty("--my", ev.clientY - r.top + "px");
    });
    e.addEventListener("pointerenter", () => toSang(ma, true));
    e.addEventListener("pointerleave", () => toSang(ma, false));
    n(".n-cuu-ho", (g) => moDichVu(ma, "cuu-ho", g));
    n(".n-xuong", (g) => moDichVu(ma, "xuong", g));
    n(".n-nhan", (g) => moTin(ma, g));
    n(".n-chuyen", (g) => moChuyen(ma, g));
    n(".n-nguon", (g) => this.batTat(g));
    n(".n-no-may", (g) => this.batTat(g));
    n(".n-huy", (g) =>
      voiNut(g, async () => {
        await lenh("huy_dich_vu", { ma, ma_phieu: this.phieu.ma });
        bao(`Đã hủy yêu cầu của ${ten(ma)}`);
      }),
    );
    n(".n-them-lenh", (g) =>
      moMenu(g, [
        { hinh: "sua", chu: "Sửa tên và biển số", lam: () => moXe(g, ma) },
        {
          hinh: "nguon",
          chu: dangChay(ma) ? "Tắt máy" : "Nổ máy",
          khoa: dangChay(ma) && phieuMo(ma),
          lam: () => this.batTat(g),
        },
        { hinh: "xoa", chu: "Xóa khỏi đội xe", nguy: true, khoa: phieuMo(ma), lam: () => moXoa(ma, g) },
      ]),
    );
    for (const g of $$("[data-tinh-huong]", e))
      g.onclick = () =>
        voiNut(g, async () => {
          await lenh("gia_lap", { ma, tinh_huong: g.dataset.tinhHuong });
          if (g.dataset.tinhHuong === "song_yeu")
            bao(`${ten(ma)} vào vùng sóng yếu trong 20 phút. Nhiều gói số liệu sẽ bị mất.`, {
              loai: "cam",
              hinh: "song",
            });
        });
    $(".ky-thuat", e).ontoggle = () => {
      const l = $("pre", e);
      l.scrollTop = l.scrollHeight;
    };

    this.lop = Object.fromEntries(["nui", "cay", "coc", "soi", "vach", "gio-tat"].map((k) => [k, $(".canh ." + k, e)]));
    this.banhXe = $$(".khung-xe .banh svg", e);
    this.banhKeo = $$(".xe-keo .banh svg", e);
    this.than = $(".than-xe", e);
    this.duong = this.vHien = this.nga = this.keoHien = 0;
    this.oTo = $(".o-to", e);
    this.keo = $(".xe-keo", e);
    this.xuong = $(".xuong", e);
    this.tram = $(".tram", e);
    this.vi = {};
    for (const k of ["oTo", "keo", "xuong", "tram"]) this.dat(k, -160, k === "oTo");
    this.rong = 300;
    $(".xuong", e).style.width = this.hinh.w + 58 + "px";
    $(".xuong", e).style.height = this.hinh.h + 36 + "px";
    new ResizeObserver(([m]) => {
      this.rong = m.contentRect.width;
    }).observe($(".canh", e));
    this.trongMan = true;
    new IntersectionObserver(([m]) => {
      this.trongMan = m.isIntersecting;
    }).observe($(".canh", e));
  }
  batTat(nut) {
    const chay = dangChay(this.ma);
    return voiNut(nut, () => lenh(chay ? "tat" : "bat", { ten: this.ma }));
  }
  // Vẽ một khung hình. Mọi lớp dùng chung quãng đường đã đi, nên bánh xe lăn đúng bằng mặt đường trôi qua.
  tien(dt) {
    if (!this.trongMan) return;
    const truoc = this.vHien;
    this.vHien += (this.tocDo - truoc) * Math.min(1, dt * 2.2); // số liệu tới 2 lần mỗi giây, nội suy cho mượt
    if (this.tocDo < 1 && this.vHien < 0.6) this.vHien = 0;
    const v = this.vHien,
      px = v * 3 * dt,
      xKeo = this.vi.keo.x ?? 0,
      dKeo = (xKeo - this.keoHien) * Math.min(1, dt * 5);
    this.keoHien += dKeo;
    if (this.vi.keo.hien && (px || Math.abs(dKeo) > 0.01)) {
      this.gocKeo = ((this.gocKeo || 0) + ((px + dKeo) / 8) * 57.3) % 360;
      for (const b of this.banhKeo) b.style.transform = `rotate(${this.gocKeo}deg)`;
    }
    if (!v && !truoc) return;
    this.duong += px;
    const d = this.duong,
      troi = (k, he_so, chuKy) => (this.lop[k].style.transform = `translateX(${-((d * he_so) % chuKy)}px)`);
    troi("nui", 0.05, 240);
    troi("cay", 0.4, 420);
    troi("coc", 0.8, 130);
    troi("soi", 1, 160);
    troi("vach", 1, 96);
    troi("gio-tat", 1.6, 260);
    this.lop["gio-tat"].style.opacity = kep((v - 110) / 130, 0, 0.75);
    const quay = `rotate(${((d / (this.hinh.d / 2)) * 57.3) % 360}deg)`;
    for (const b of this.banhXe) b.style.transform = quay;
    this.e.classList.toggle("nhanh", v > 115);
    // Tăng tốc thì ngóc đầu, phanh thì chúi đầu, chạy thì rung nhẹ theo mặt đường.
    this.nga += (kep((truoc - v) / Math.max(dt, 0.004) / 45, -1, 1) - this.nga) * Math.min(1, dt * 6);
    const xoc = v ? Math.sin(d / 17) * 0.35 + Math.sin(d / 41) * 0.45 : 0;
    this.than.style.transform = `translateY(${xoc.toFixed(2)}px) rotate(${((this.nga * 120) / this.hinh.w).toFixed(2)}deg)`;
  }
  // Đặt vị trí một vật trong cảnh. Vật vừa hiện ra thì xuất phát từ chỗ "tu" chứ không trượt từ vị trí cũ.
  dat(k, x, hien = true, tu) {
    const e = this[k],
      cu = this.vi[k];
    if (!hien) {
      if (cu?.hien !== false) e.classList.add("an");
      this.vi[k] = { hien: false };
      return;
    }
    if (cu?.hien === false && tu != null) {
      e.style.transition = "none";
      e.style.transform = `translateX(${tu}px)`;
      void e.offsetWidth;
      e.style.transition = "";
    }
    if (!cu?.hien) e.classList.remove("an");
    if (cu?.x !== x) e.style.transform = `translateX(${x}px)`;
    this.vi[k] = { x, hien: true };
  }

  ve() {
    const { e, ma } = this,
      xe = xeTheoMa(ma),
      x = soLieu(ma),
      chay = dangChay(ma),
      coTT = !!S.trung_tam;
    this.lienLac = chay && coTT && !!x?.online;
    const [muc, chu] = !chay
      ? ["tat", "Đã tắt máy"]
      : !this.lienLac
        ? ["mat", x && !coTT ? "Mất liên lạc" : x?.udp_nhan ? "Mất liên lạc" : "Đang nổ máy"]
        : x.trang_thai === "chay" && x.su_co.length
          ? ["lo", tenSuCo(ma, x.su_co[0])]
          : x.trang_thai === "do_xang"
            ? ["viec", "Đang đổ " + thuong(this.L.nhien_lieu)]
            : TRANG_THAI[x.trang_thai];
    this.muc = muc;
    e.dataset.muc = muc;
    e.classList.toggle("tat", !chay);
    datChu($("h3", e), xe.ten);
    datChu($(".bien-so", e), xe.bien_so);
    datChu($(".tinh-trang", e), chu);
    const nguon = $(".n-nguon", e);
    nguon.title = chay ? "Tắt máy" : "Nổ máy";
    nguon.setAttribute("aria-label", nguon.title + " " + xe.ten);
    nguon.disabled = chay && !!phieuMo(ma);
    $(".n-them-lenh", e).setAttribute("aria-label", "Thao tác khác với " + xe.ten);

    if (x) this.veSoLieu(x, chay);
    this.vePhieu(xe, x);
    this.veNut(x, chay);
    this.veCanh(x, chay);
    if (e.contains($(".ky-thuat[open]", e))) {
      datChu(
        $(".ky-thuat p", e),
        x
          ? `UDP nhận ${x.udp_nhan} gói, mất ${x.udp_mat} gói, trễ ${so(x.udp_tre_ms, 2)} ms. Luồng TCP nhận ${x.luong_nhan} mẫu, trễ ${so(x.luong_tre_ms, 2)} ms.`
          : "Chưa có số liệu.",
      );
      const l = $("pre", e),
        log = S.tien_trinh[ma].nhat_ky.join("\n");
      if (l.textContent !== log) {
        const cuoi = l.scrollHeight - l.scrollTop - l.clientHeight < 30;
        l.textContent = log;
        if (cuoi) l.scrollTop = l.scrollHeight;
      }
    }
  }
  veSoLieu(x, chay) {
    const { e } = this,
      v = chay ? x.toc_do : 0,
      L = this.L,
      nl = DM.nguong_nhien_lieu;
    datChu($(".toc", e), so(v));
    $(".kim", e).style.transform = `rotate(${(Math.min(L.dong_ho, v) / L.dong_ho) * 180}deg)`;
    const thanh = (s, chu, tiLe, muc) => {
      const d = $(s, e);
      d.className = s.slice(1) + (muc ? " " + muc : "");
      datChu($("b", d), chu);
      $("u", d).style.transform = `scaleX(${kep(tiLe, 0, 1)})`;
    };
    thanh(
      ".do-nhiet",
      so(x.nhiet_do) + " °C",
      (x.nhiet_do - 30) / 100,
      x.nhiet_do > L.nguong_nhiet ? "do" : x.nhiet_do > L.nguong_nhiet - 7 ? "cam" : "",
    );
    thanh(
      ".do-xang",
      so(x.nhien_lieu) + "%",
      x.nhien_lieu / 100,
      x.nhien_lieu < nl ? "do" : x.nhien_lieu < 2 * nl ? "cam" : "",
    );
    thanh(
      ".do-lop",
      so(x.ap_suat, 1) + " bar",
      x.ap_suat / L.lop / 1.13,
      x.ap_suat < L.nguong_lop ? "do" : x.ap_suat < L.lop * 0.88 ? "cam" : "",
    );
    datChu($(".km", e), so(x.quang_duong, 1) + " km");
    const han = $(".han", e);
    datChu(han, x.con_bao_duong > 0 ? so(x.con_bao_duong) + " km" : "Đã quá hạn");
    han.classList.toggle("gan", sapBaoDuong(this.ma, x));
    const s = !this.lienLac ? 0 : x.song > 0.9 ? 4 : x.song > 0.78 ? 3 : x.song > 0.6 ? 2 : 1,
      song = $(".song", e);
    song.dataset.vach = s;
    datChu($("span", song), ["Mất", "Rất yếu", "Yếu", "Khá", "Tốt"][s]);
    const baoDong = this.lienLac && (this.muc === "hong" || !!x.su_co.length) && !phieuMo(this.ma);
    e.classList.toggle("bao", baoDong);
  }

  /* ---------- Phiếu dịch vụ: từng bước, còn bao lâu */
  vePhieu(xe) {
    const { e, ma } = this,
      khung = $(".cong-viec", e);
    let p = phieuMo(ma);
    if (!p) {
      const vua = tt?.phieu.find((q) => q.ma_xe === ma && q.trang_thai === "xong");
      if (vua && vua.xong_luc > xe.tao_luc && Date.now() / 1000 - vua.xong_luc < 9 && vua.cac_buoc.length) p = vua;
    }
    const moi = p && this.phieu?.ma !== p.ma;
    this.phieu = p;
    if (!p) {
      this.tienDo = null;
      if (!khung.hidden && !khung.dangTat) {
        khung.dangTat = true;
        const an = () => {
          khung.hidden = true;
          khung.dangTat = false;
        };
        if (hieuUng)
          khung
            .animate([{ opacity: 1 }, { opacity: 0, transform: "scale(.96)" }], { duration: 260 })
            .finished.then(an, an);
        else an();
      }
      return;
    }
    const dv = DON_VI[p.don_vi],
      chay = dangChay(p.don_vi) && !!S.trung_tam,
      lam = p.trang_thai === "dang_lam",
      xong = p.trang_thai === "xong";
    khung.className =
      "cong-viec" +
      (p.don_vi === "xuong" ? " xuong-lam" : "") +
      (xong ? " xong" : lam ? "" : " cho") +
      (!chay && !xong ? " dung-lai" : "");
    khung.hidden = false;
    if (moi) {
      this.khoaBuoc = null;
      if (theCanXem === ma) {
        theCanXem = null;
        setTimeout(() => khung.scrollIntoView({ behavior: hieuUng ? "smooth" : "auto", block: "nearest" }), 60);
      }
      if (hieuUng)
        khung.animate(
          [
            { opacity: 0, transform: "translateY(-10px) scale(.96)" },
            { opacity: 1, transform: "none" },
          ],
          { duration: 380, easing: "cubic-bezier(.2,.9,.25,1.1)" },
        );
    }
    $("header use", khung).setAttribute("href", "#i-" + (xong ? "xong" : DON_VI[p.don_vi].bt));

    const b = lam ? p.cac_buoc[p.buoc] : null,
      tong = p.cac_buoc.reduce((t, c) => t + c.phut, 0) || 1,
      truoc = p.cac_buoc.slice(0, p.buoc).reduce((t, c) => t + c.phut, 0);
    if (!lam) this.daQua = 0;
    else if (chay || this.khoaQua !== p.ma + p.buoc)
      this.daQua = kep((((Date.now() / 1000 - p.buoc_luc) * DM.he_so) / 60) * DM.nhanh, 0, b.phut);
    this.khoaQua = p.ma + p.buoc;
    const con = Math.ceil(tong - truoc - this.daQua);
    this.tienDo = xong ? 1 : lam ? (truoc + this.daQua) / tong : 0;
    this.buocTiLe = lam ? this.daQua / b.phut : 0;

    const truocMinh = (tt?.phieu || []).filter(
      (q) => q.don_vi === p.don_vi && ["cho_nhan", "cho_luot"].includes(q.trang_thai) && q.tao_luc < p.tao_luc,
    ).length;
    const [td, mo, phai] = xong
      ? ["Đã xong", `${dv.goi}, ${p.doi}, phiếu ${p.ma}`, `Hết ${so(((p.xong_luc - p.tao_luc) * DM.he_so) / 60)} phút`]
      : lam && !chay
        ? [`Tạm dừng: ${thuong(b.ten)}`, `${dv.goi} đang nghỉ, sẽ làm tiếp từ bước này`, `Còn ${con} phút`]
        : lam
          ? [b.ten, `${dv.goi}, ${p.doi}, phiếu ${p.ma}`, `Còn ${con} phút`]
          : !chay
            ? ["Phiếu được giữ lại", `${dv.goi} đang nghỉ, sẽ làm khi trực lại. Phiếu ${p.ma}`, ""]
            : p.trang_thai === "cho_luot"
              ? ["Chờ tới lượt", `${dv.goi} đã nhận phiếu ${p.ma}`, truocMinh ? `Thứ ${truocMinh + 1}` : "Kế tiếp"]
              : [`Đang báo ${thuong(dv.goi)}`, `Phiếu ${p.ma}: ${p.ten_viec}`, ""];
    datChu($("h4", khung), td);
    datChu($("header p", khung), mo);
    datChu($("strong", khung), phai);
    $(".duong-tien-do i", khung).style.transform = `scaleX(${this.tienDo})`;
    const thanh = $(".duong-tien-do", khung);
    $(".xe-chay", khung).style.transform = `translateX(${this.tienDo * thanh.clientWidth}px)`;

    const khoa = p.ma + "/" + p.cac_buoc.length;
    if (this.khoaBuoc !== khoa) {
      this.khoaBuoc = khoa;
      $("ol", khung).replaceChildren(
        ...p.cac_buoc.map((c) =>
          tao(
            "li",
            {},
            tao("i", {}, bt("xong")),
            tao("span", {}, c.ten, c.phat_hien_them ? tao("small", {}, "Phát hiện thêm khi kiểm tra") : null),
            tao("em"),
          ),
        ),
      );
    }
    $$("ol li", khung).forEach((li, i) => {
      const c = p.cac_buoc[i],
        da = i < p.buoc || xong,
        dang = lam && i === p.buoc;
      li.className = da ? "da" : dang ? "dang" : "";
      datChu(
        $("em", li),
        da
          ? "Xong"
          : dang && c.km
            ? `Còn ${so(c.km * (1 - this.buocTiLe), 1)} km`
            : dang
              ? `${Math.floor(this.daQua)}/${c.phut} phút`
              : `${c.phut} phút`,
      );
    });
    $(".n-huy", khung).hidden = xong || (lam && b.kieu !== "di_chuyen");
    if (xong && this.xongLuc !== p.xong_luc) {
      this.xongLuc = p.xong_luc;
      const n = (tt.phieu || []).length;
      if (n && Date.now() / 1000 - p.xong_luc < 3) bao(`${ten(ma)} đã xong, chạy tiếp được rồi`);
    }
  }
  veNut(x, chay) {
    const { e } = this,
      mo = !!phieuMo(this.ma),
      ll = this.lienLac,
      suCo = x?.su_co || [];
    $(".n-no-may", e).hidden = chay;
    for (const s of [".n-cuu-ho", ".n-xuong"]) {
      $(s, e).hidden = !chay || mo;
      $(s, e).disabled = !ll;
    }
    $(".n-chuyen", e).hidden = !chay;
    $(".n-chuyen", e).disabled = !ll;
    $(".n-nhan", e).disabled = !dangChay("trung-tam");
    // Tới lúc phải bấm thì cả thẻ rung từng nhịp: cứu hộ rung mạnh và dày hơn, bảo dưỡng nhẹ và thưa hơn.
    const goiCuuHo = ll && !mo && !!suCo.length,
      goiXuong = ll && !mo && !suCo.length && sapBaoDuong(this.ma, x);
    $(".n-cuu-ho", e).classList.toggle("can-bam", goiCuuHo);
    $(".n-xuong", e).classList.toggle("can-bam", goiXuong);
    e.classList.toggle("rung-cuu", goiCuuHo);
    e.classList.toggle("rung-bd", goiXuong);
    $(".gia-lap", e).hidden = !chay;
    for (const g of $$("[data-tinh-huong]", e))
      g.disabled =
        !ll ||
        suCo.includes(g.dataset.tinhHuong) ||
        (g.dataset.tinhHuong === "toi_han" && sapBaoDuong(this.ma, x)) ||
        (mo && g.dataset.tinhHuong !== "song_yeu");
  }

  /* ---------- Cảnh đường */
  veCanh(x, chay) {
    const { e } = this,
      W = this.rong,
      p = this.phieu,
      lam = p?.trang_thai === "dang_lam",
      b = lam ? p.cac_buoc[p.buoc] : null,
      t = this.buocTiLe,
      di = b?.kieu === "di_chuyen";
    const suCo = x?.su_co || [],
      sua = b?.kieu === "lam",
      trong = lam && p.don_vi === "xuong",
      ngoai = lam && p.don_vi === "cuu-ho",
      keoVe = trong && di && x?.trang_thai === "duoc_keo";
    const w = this.hinh.w,
      cho = ngoai ? kep(W * 0.56, 116, Math.max(116, W - w - 6)) : keoVe ? W * 0.12 : (W - w) * 0.42;
    this.dat("oTo", Math.round(cho));
    // Cứu hộ chạy từ mép trái tới đỗ sau xe. Khi kéo về xưởng thì đi trước và kéo xe theo.
    this.dat(
      "keo",
      Math.round(ngoai ? (di ? -115 + (cho - 113 + 115) * t : cho - 113) : cho + w - 10),
      ngoai || keoVe,
      -115,
    );
    this.dat("xuong", Math.round(di ? W + 12 + (cho - 29 - W - 12) * t : cho - 29), trong, W + 12);
    this.dat("tram", Math.round(cho + w), chay && x?.trang_thai === "do_xang", W + 10);
    this.tocDo = chay && this.lienLac && x ? x.toc_do : 0;
    const co = (lop, bat) => this.oTo.classList.toggle(lop, !!bat);
    co("den-khan", chay && (suCo.length || x?.trang_thai === "dung") && !trong);
    co("xep-lop", suCo.includes("xi_lop") && !(sua && b.viec === "thay_lop" && t > 0.5));
    co("boc-khoi", suCo.includes("qua_nhiet") && !(sua && b.viec === "lam_mat" && t > 0.5));
    co("nang", sua && (trong || b.viec === "thay_lop"));
    co("trong-xuong", trong);
    co("co-tho", lam && !di);
    co("toe-lua", sua && b.viec !== "tiep_xang" && b.viec !== "thay_dau");
    if (lam && !di) $(".dang-lam use", e).setAttribute("href", "#i-" + (BT_VIEC[b.viec] || "bao-duong"));
    if (sua)
      this.oTo.style.setProperty(
        "--tx",
        { thay_lop: this.hinh.banh[0] + "px", lam_mat: w - 16 + "px" }[b.viec] || w / 2 + "px",
      );
  }
}

/* ================================================================ Cột phải */
function viecCanLam() {
  const ds = [];
  if (!dangChay("trung-tam"))
    ds.push({
      khoa: "tt",
      hinh: "canh-bao",
      td: "Trung tâm đang ngừng",
      mo: "Xe vẫn chạy nhưng không ai nhận số liệu.",
      nut: { hinh: "nguon", chu: "Bật lại", lam: (g) => batTat("trung-tam", g) },
    });
  for (const [t, d] of Object.entries(DM.don_vi)) {
    const cho = (tt?.phieu || []).filter(
      (p) => p.don_vi === t && ["cho_nhan", "cho_luot", "dang_lam"].includes(p.trang_thai),
    ).length;
    if (!dangChay(t) && cho)
      ds.push({
        khoa: t + cho,
        nhe: true,
        hinh: DON_VI[t].bt,
        td: `${d.ten} đang nghỉ`,
        mo: `${cho} phiếu đang chờ họ trực lại.`,
        nut: { hinh: "nguon", chu: "Cho trực lại", lam: (g) => batTat(t, g) },
      });
  }
  for (const xe of S.doi_xe) {
    const x = soLieu(xe.ma),
      t = the.get(xe.ma);
    if (!t?.lienLac || phieuMo(xe.ma)) continue;
    if (x.su_co.length)
      ds.push({
        khoa: xe.ma + x.su_co + t.muc,
        hinh: BT_SU_CO[x.su_co[0]],
        td: `${xe.ten}: ${x.su_co.map((s) => thuong(tenSuCo(xe.ma, s))).join(", ")}`,
        mo: t.muc === "hong" ? "Xe đã dừng bên đường." : "Xe đang chạy chậm, cần dừng sớm.",
        nut: { hinh: "cuu-ho", mau: "cam", chu: "Gọi cứu hộ", lam: (g) => moDichVu(xe.ma, "cuu-ho", g) },
      });
    else if (sapBaoDuong(xe.ma, x))
      ds.push({
        khoa: xe.ma + "bd",
        nhe: true,
        hinh: "bao-duong",
        td: `${xe.ten}: tới hạn bảo dưỡng`,
        mo: "Nên đưa vào xưởng trong hôm nay.",
        nut: { hinh: "xuong", mau: "lam", chu: "Đưa vào xưởng", lam: (g) => moDichVu(xe.ma, "xuong", g) },
      });
  }
  return ds;
}
let khoaCanLam = null;
function veCanLam() {
  const ds = viecCanLam(),
    khoa = ds.map((d) => d.khoa).join() + "/" + S.doi_xe.length;
  veTomTat(ds.length);
  if (khoa === khoaCanLam) return;
  khoaCanLam = khoa;
  datChu($("#can-xu-ly .dem"), ds.length ? String(ds.length) : "");
  $("#can-xu-ly ul").replaceChildren(
    ...(ds.length
      ? ds.map((d) =>
          tao(
            "li",
            { class: d.nhe ? "nhe" : "" },
            bt(d.hinh),
            tao("b", {}, d.td),
            tao("p", {}, d.mo),
            tao(
              "button",
              { class: "nut nho", "data-mau": d.nut.mau, onclick: (e) => d.nut.lam(e.currentTarget) },
              bt(d.nut.hinh, "b-" + d.nut.hinh),
              d.nut.chu,
            ),
          ),
        )
      : [tao("li", { class: "on" }, bt("xong"), S.doi_xe.length ? "Mọi xe đều ổn" : "Chưa có gì cần xử lý")]),
  );
}
function veTomTat(canLam) {
  const ds = [...the.values()],
    dem = (m) => ds.filter((t) => t.muc === m).length,
    muc = [
      ["", S.doi_xe.length, "xe"],
      ["", dem("ok") + dem("lo"), "đang chạy"],
      ["viec", dem("viec"), "đang có việc"],
      ["lo", canLam, "cần xử lý"],
    ];
  const o = $("#tom-tat"),
    khoa = muc.map((m) => m[1]).join();
  if (o.khoa === khoa) return;
  o.khoa = khoa;
  o.replaceChildren(
    ...muc
      .filter((m, i) => i === 0 || m[1])
      .map(([lop, n, chu]) => tao("span", { class: lop }, tao("b", {}, String(n)), " " + chu)),
  );
}
function batTat(t, nut) {
  const chay = dangChay(t);
  return voiNut(nut, async () => {
    await lenh(chay ? "tat" : "bat", { ten: t });
    if (t === "trung-tam")
      noi(
        "Trung tâm",
        chay
          ? "Đã ngừng. Xe vẫn chạy, số liệu gửi đi trong lúc này bị mất."
          : "Hoạt động trở lại. Các xe tự nối lại và nhận tin còn giữ.",
      );
    else
      noi(
        DM.don_vi[t].ten,
        chay
          ? "Đã nghỉ. Phiếu và tin quan trọng gửi tới sẽ được giữ lại."
          : "Trực lại. Phiếu và tin đang chờ được giao ngay.",
      );
  });
}
const hangBP = {};
function veBoPhan() {
  for (const t of ["trung-tam", ...Object.keys(DM.don_vi)]) {
    const d = DM.don_vi[t],
      chay = dangChay(t);
    const o = (hangBP[t] ??= (() => {
      const ct = tao("button", { class: "cong-tac", role: "switch", onclick: (e) => batTat(t, e.currentTarget) });
      const e = tao(
        "div",
        { class: "bp", style: `--mau:${DON_VI[t]?.mauCss || "var(--ngoc)"}` },
        bt(DON_VI[t]?.bt || "nhip"),
        tao("b", {}, ten(t)),
        ct,
        tao("p"),
        d ? tao("ul") : null,
      );
      $("#bo-phan > div").append(e);
      return { e, ct };
    })());
    o.e.classList.toggle("tat", !chay);
    o.ct.setAttribute("aria-checked", chay);
    o.ct.setAttribute("aria-label", ten(t));
    o.ct.title = chay ? (d ? "Cho nghỉ" : "Ngừng trung tâm") : d ? "Cho trực lại" : "Bật lại trung tâm";
    if (!d) {
      datChu(
        $("p", o.e),
        chay
          ? S.doi_xe.length
            ? `Đang nhận số liệu của ${[...the.values()].filter((x) => x.lienLac).length} xe`
            : "Đang hoạt động, chưa có xe"
          : "Đã ngừng, không nhận được số liệu",
      );
      continue;
    }
    const ban = doiBan(t),
      cho = (tt?.phieu || []).filter((p) => p.don_vi === t && ["cho_nhan", "cho_luot"].includes(p.trang_thai)).length,
      tin = tt?.tin_cho[t] || 0;
    datChu(
      $("p", o.e),
      !chay
        ? tin
          ? `Đang nghỉ, ${tin} phiếu và tin đang chờ`
          : "Đang nghỉ"
        : cho
          ? `${cho} phiếu chờ tới lượt`
          : ban.length
            ? "Đang làm việc"
            : "Đang trực, chưa có việc",
    );
    const khoa =
      chay +
      d.doi
        .map((x) => ban.find((p) => p.doi === x))
        .map((p) => (p ? p.ma_xe + p.buoc + ten(p.ma_xe) : ""))
        .join("|");
    if (o.khoa !== khoa) {
      o.khoa = khoa;
      $("ul", o.e).replaceChildren(
        ...d.doi.map((x) => {
          const p = ban.find((q) => q.doi === x),
            chu = p ? `${x}: ${ten(p.ma_xe)}, ${thuong(p.cac_buoc[p.buoc].ten)}` : `${x}: ${chay ? "rảnh" : "nghỉ"}`;
          return tao("li", { class: p ? "ban" : "", title: chu }, chu);
        }),
      );
    }
  }
}
let hdCuoi = null;
function veHoatDong() {
  const ol = $("#hoat-dong ol"),
    dau = hdCuoi === null,
    moi = S.hoat_dong.filter((h) => h.id > (hdCuoi ?? 0));
  if (!moi.length) {
    if (dau) {
      hdCuoi = 0;
      ol.append(tao("li", { class: "trong" }, "Các thao tác và tin nhắn sẽ hiện ở đây."));
    }
    return;
  }
  hdCuoi = moi.at(-1).id;
  $(".trong", ol)?.remove();
  for (const h of moi) {
    const nguon = h.xe && (xeTheoMa(h.xe) || h.xe) ? ten(h.xe) : null,
      baoDong = h.mo_ta.startsWith("Báo động"),
      tin = h.loai === "tam_thoi" && h.mo_ta.includes("nhắn trung tâm");
    ol.prepend(
      tao(
        "li",
        { class: (dau ? "" : "moi") + (baoDong ? " bao-dong" : "") },
        tao("time", {}, gio(h.luc)),
        tao("span", {}, nguon ? tao("b", {}, nguon + ": ") : null, nguon ? thuong(h.mo_ta) : h.mo_ta),
      ),
    );
    if (dau) continue;
    if (baoDong)
      bao(`${nguon}: ${thuong(h.mo_ta.slice(10))}`, {
        loai: "do",
        hinh: "canh-bao",
        lau: 8,
        nut: phieuMo(h.xe)
          ? null
          : {
              hinh: "cuu-ho",
              mau: "cam",
              chu: "Gọi cứu hộ",
              lam: (g) => moDichVu(h.xe, "cuu-ho", the.get(h.xe)?.e || g),
            },
      });
    else if (tin)
      bao(`${nguon || h.mo_ta.split(" nhắn ")[0]} trả lời: ${h.mo_ta.split("“")[1]?.split("”")[0] || ""}`, {
        hinh: "tin",
      });
  }
  while (ol.children.length > 60) ol.lastChild.remove();
}

/* ================================================================ Các hộp thoại */
/* ---------- Thêm xe, sửa xe */
const TEN_GOI_Y = {
  con: ["Xe công tác", "Xe trực đêm"],
  suv: ["Xe gia đình", "Xe đưa đón"],
  ban_tai: ["Xe công trường", "Xe kỹ thuật"],
  tai: ["Xe giao hàng", "Xe chở kho"],
  khach: ["Xe tuyến 1", "Xe đón nhân viên"],
  sieu: ["Xe trình diễn", "Xe đường đua"],
};
function moXe(goc, ma) {
  const hop = $("#hop-xe"),
    f = $("form", hop),
    xe = ma && xeTheoMa(ma),
    dung = new Set(S.doi_xe.map((x) => x.ma)),
    trong = DM.ma_xe.filter((m) => !dung.has(m));
  if (!xe && !trong.length) {
    bao(`Đội xe đã đủ ${DM.ma_xe.length} xe. Xóa bớt một xe để thêm xe mới.`, { loai: "cam", hinh: "canh-bao" });
    return;
  }
  datChu($("h2", hop), xe ? "Sửa thông tin xe" : "Thêm xe");
  $(".xac-nhan", hop).textContent = xe ? "Lưu" : "Thêm xe";
  f.ten.value = xe?.ten || "";
  f.bien_so.value = xe?.bien_so || "";
  let chon = ma || trong[0],
    loai = xe?.loai || "con";
  const xem = () => {
    $("form", hop).style.setProperty("--mau-xe", mauXe(chon));
    datChu($(".bien", hop), f.bien_so.value.trim().toUpperCase() || chon);
    f.ten.placeholder = `Xe ${Number(chon.slice(2))}`;
  };
  $(".chon-ma", hop).hidden = !!xe;
  $(".chon-ma div", hop).replaceChildren(
    ...(xe ? [] : trong).map((m) =>
      tao(
        "label",
        {},
        tao("input", {
          type: "radio",
          name: "ma",
          value: m,
          checked: m === chon,
          onchange: () => {
            chon = m;
            xem();
          },
        }),
        tao("span", {}, m),
      ),
    ),
  );
  const daCo = new Set(S.doi_xe.map((x) => x.ten));
  const doiLoai = () => {
    const L = DM.loai_xe[loai],
      mau = $(".o-to-mau", hop);
    dungXe(mau, loai);
    if (hieuUng)
      mau.animate([{ transform: "translateX(-60px)", opacity: 0 }, {}], { duration: 380, easing: "ease-out" });
    datChu(
      $(".chon-loai p", hop),
      `Chạy ${L.toc_do[0]} tới ${L.but_toc || L.toc_do[1]} km/h, bình ${L.binh} lít ${thuong(L.nhien_lieu)}, lốp ${so(L.lop, 1)} bar, bảo dưỡng mỗi ${so(L.bao_duong)} km`,
    );
    goiY(
      $(".goi-y", hop),
      TEN_GOI_Y[loai].filter((t) => !daCo.has(t)),
      (t) => {
        f.ten.value = t;
        f.ten.focus();
      },
    );
  };
  $(".chon-loai", hop).hidden = !!xe;
  $(".chon-loai div", hop).replaceChildren(
    ...Object.entries(DM.loai_xe).map(([k, L]) =>
      tao(
        "label",
        {},
        tao("input", {
          type: "radio",
          name: "loai",
          value: k,
          checked: k === loai,
          onchange: () => {
            loai = k;
            doiLoai();
          },
        }),
        tao("span", {}, hinh(k, "mau-loai"), L.ten),
      ),
    ),
  );
  doiLoai();
  f.bien_so.oninput = xem;
  xem();
  hop.khiGui = (nut) =>
    voiNut(
      nut,
      async () => {
        const kq = await lenh(xe ? "sua_xe" : "them_xe", {
          ma: chon,
          loai,
          ten: f.ten.value,
          bien_so: f.bien_so.value,
        });
        await dongHop(hop);
        if (xe) bao("Đã lưu thông tin xe");
        else theMoi = kq.ma;
      },
      loiHop(hop),
    );
  moHop(hop, goc);
  f.ten.focus();
  if (xe) f.ten.select();
}
let theMoi = null,
  theCanXem = null; // xe vừa thêm, xe vừa gửi đi sửa: cuộn tới khi thẻ hiện ra

/* ---------- Gọi cứu hộ, đưa vào xưởng */
function moDichVu(ma, donVi, goc) {
  if (!the.get(ma)?.lienLac) {
    bao(`Chưa liên lạc được với ${ten(ma)}`, { loai: "cam", hinh: "canh-bao" });
    return;
  }
  if (phieuMo(ma)) {
    toiThe(ma);
    return;
  }
  const hop = $("#hop-dich-vu"),
    f = $("form", hop),
    dv = DM.don_vi[donVi],
    cuuHo = donVi === "cuu-ho",
    ranh = dv.doi.length - doiBan(donVi).length;
  hop.style.setProperty("--mau", DON_VI[donVi].mauCss);
  $(".bieu-tuong use", hop).setAttribute("href", "#i-" + DON_VI[donVi].bt);
  datChu($("h2", hop), cuuHo ? `Gọi cứu hộ cho ${ten(ma)}` : `Đưa ${ten(ma)} vào xưởng`);
  $(".xac-nhan", hop).textContent = cuuHo ? "Gọi cứu hộ" : "Đưa vào xưởng";
  $(".xac-nhan", hop).dataset.mau = DON_VI[donVi].mau;
  const o = $(".don-vi", hop);
  o.classList.toggle("nghi", !dangChay(donVi) || !ranh);
  datChu(
    o,
    !dangChay(donVi)
      ? `${dv.ten} đang nghỉ. Phiếu được giữ lại và làm ngay khi họ trực lại.`
      : ranh
        ? `${dv.ten} đang trực, ${DON_VI[donVi].ranh(ranh)}`
        : `${DON_VI[donVi].kin}, phiếu sẽ chờ tới lượt`,
  );
  const viec = Object.entries(DM.viec).filter(([, v]) => v.don_vi.includes(donVi));
  const phutLam = (v) => Math.round(DM.viec[v].phut * loaiXe(ma).cong);
  const uoc = () => {
    const c = new FormData(f).getAll("viec");
    datChu(
      $(".uoc-tinh", hop),
      c.length
        ? `Dự kiến khoảng ${c.reduce((t, v) => t + phutLam(v), cuuHo ? 13 : 15)} phút, tính cả lúc di chuyển.`
        : cuuHo
          ? "Xe không báo sự cố nào. Chọn việc theo lời tài xế."
          : "Chọn ít nhất một việc.",
    );
    $(".loi", hop).textContent = "";
  };
  // Việc khớp với sự cố xe đang báo thì chọn sẵn. Xe báo thêm lỗi lúc hộp thoại đang mở thì chọn thêm.
  let suCo = null;
  hop.lamMoi = () => {
    const nay = soLieu(ma).su_co;
    if (suCo?.join() === nay.join()) return;
    const daChon = suCo ? new FormData(f).getAll("viec") : [],
      dung = viec.filter(([, v]) => nay.includes(v.su_co)).map((v) => v[0]);
    const san = new Set([...daChon, ...dung, ...(!suCo && !dung.length && !cuuHo ? ["bao_duong"] : [])]);
    suCo = nay;
    $(".chon-viec div", hop).replaceChildren(
      ...[...viec]
        .sort((a, b) => dung.includes(b[0]) - dung.includes(a[0]))
        .map(([k, v]) =>
          tao(
            "label",
            {},
            tao("input", { type: "checkbox", name: "viec", value: k, checked: san.has(k), onchange: uoc }),
            bt(BT_VIEC[k]),
            tao("span", {}, v.ten, dung.includes(k) ? tao("small", {}, "Xe đang báo lỗi này") : null),
            tao("em", {}, phutLam(k) + " phút"),
          ),
        ),
    );
    uoc();
  };
  f.ghi_chu.value = "";
  hop.lamMoi();
  hop.khiGui = (nut) => {
    const cac_viec = new FormData(f).getAll("viec");
    if (!cac_viec.length) {
      loiHop(hop)("Hãy chọn ít nhất một việc");
      return;
    }
    voiNut(
      nut,
      async () => {
        theCanXem = ma;
        try {
          await lenh("dich_vu", { ma, don_vi: donVi, cac_viec, ghi_chu: f.ghi_chu.value });
        } catch (e) {
          theCanXem = null;
          throw e;
        }
        await dongHop(hop);
      },
      loiHop(hop),
    );
  };
  moHop(hop, goc);
  $(".xac-nhan", hop).focus({ preventScroll: true });
}

/* ---------- Nhắn tin */
const CAU_SAN = {
  xe: ["Về bãi ngay", "Xong việc thì báo lại", "Đi chậm lại, đường trơn", "Gọi về trung tâm"],
  donVi: ["Chuẩn bị thêm một đội", "Kiểm tra lại lốp dự phòng", "Báo lại khi xong việc"],
};
function moTin(den, goc) {
  const hop = $("#hop-tin"),
    f = $("form", hop),
    nhom = (nhan, ds) =>
      ds.length ? tao("optgroup", { label: nhan }, ...ds.map(([v, c]) => tao("option", { value: v }, c))) : null;
  f.den.replaceChildren(
    ...[
      nhom(
        "Tài xế",
        S.doi_xe.map((x) => [x.ma, x.ten]),
      ),
      nhom(
        "Bộ phận",
        Object.entries(DM.don_vi).map(([k, d]) => [k, d.ten]),
      ),
    ].filter(Boolean),
  );
  if (den) f.den.value = den;
  const doi = () => {
    const t = f.den.value,
      laXe = !(t in DM.don_vi),
      chay = dangChay(t);
    $(".don-vi", hop).classList.toggle("nghi", !chay);
    datChu($(".don-vi", hop), chay ? "Đang mở máy, sẽ nhận được ngay" : laXe ? "Xe đang tắt máy" : "Đang nghỉ");
    goiY($(".goi-y", hop), CAU_SAN[laXe ? "xe" : "donVi"], (c) => {
      f.noi_dung.value = c;
      f.noi_dung.focus();
    });
  };
  f.den.onchange = doi;
  doi();
  f.noi_dung.value = "";
  hop.khiGui = (nut) =>
    voiNut(
      nut,
      async () => {
        const t = f.den.value,
          giu = !!f.quan_trong.value,
          kq = await lenh("nhan_tin", { den: t, noi_dung: f.noi_dung.value, quan_trong: giu });
        await dongHop(hop);
        if (kq.da_giao) bao(`Đã gửi tới ${ten(t)}`, { hinh: "tin" });
        else if (giu)
          bao(
            t in DM.don_vi
              ? `${ten(t)} đang nghỉ. Tin được giữ lại, họ sẽ nhận khi trực lại.`
              : `${ten(t)} đang tắt máy. Tin được giữ lại, tài xế sẽ nhận khi nổ máy.`,
            { loai: "cam", hinh: "tin", lau: 7 },
          );
        else
          bao(`${ten(t)} đang ${t in DM.don_vi ? "nghỉ" : "tắt máy"} nên không nhận được tin này.`, {
            loai: "do",
            hinh: "canh-bao",
            lau: 7,
          });
      },
      loiHop(hop),
    );
  moHop(hop, goc);
  f.noi_dung.focus();
}

/* ---------- Tính chuyến đi */
function moChuyen(ma, goc) {
  const hop = $("#hop-chuyen"),
    f = $("form", hop),
    kqo = $(".ket-qua", hop);
  datChu($("h2", hop), "Tính chuyến đi cho " + ten(ma));
  hop.style.setProperty("--mau-xe", mauXe(ma));
  const nl = thuong(loaiXe(ma).nhien_lieu);
  $(".hanh-trinh use", hop).setAttribute("href", "#v-" + xeTheoMa(ma).loai);
  datChu($(".nl-can", hop), loaiXe(ma).nhien_lieu + " cần");
  datChu($(".nl-con", hop), loaiXe(ma).nhien_lieu + " còn");
  kqo.hidden = true;
  goiY(
    $(".goi-y", hop),
    [20, 50, 100, 250].map((k) => ({ chu: k + " km", k })),
    (c) => {
      f.km.value = c.k;
      f.requestSubmit();
    },
  );
  hop.khiGui = (nut) =>
    voiNut(
      nut,
      async () => {
        $(".loi", hop).textContent = "";
        const r = await lenh("tinh_chuyen", { ma, km: f.km.value }),
          du = r.con_lit - r.can_lit;
        kqo.hidden = false;
        datChu($(".phut span", kqo), `cho ${so(r.km, r.km % 1 ? 1 : 0)} km`);
        datChu($(".v", kqo), so(r.toc_do, 1) + " km/h");
        datChu($(".t", kqo), so(r.tieu_thu, 1) + " lít/100 km");
        datChu($(".can", kqo), so(r.can_lit, 1) + " lít");
        datChu($(".con", kqo), so(r.con_lit, 1) + " lít");
        const kl = $(".ket-luan", kqo);
        kl.classList.toggle("thieu", du < 3);
        datChu(
          kl,
          du < 0
            ? `Thiếu ${so(-du, 1)} lít, cần đổ ${nl} dọc đường`
            : du < 3
              ? `Vừa đủ ${nl}, nên đổ thêm trước khi đi`
              : `Đủ ${nl}, tới nơi còn khoảng ${so(du)} lít`,
        );
        const b = $(".phut b", kqo),
          ket = phutChu(r.phut),
          thanh = $(".hanh-trinh", kqo);
        if (!hieuUng) {
          datChu(b, ket);
          return;
        }
        kqo.animate(
          [
            { opacity: 0, transform: "translateY(12px)" },
            { opacity: 1, transform: "none" },
          ],
          { duration: 280, easing: "ease-out" },
        );
        const tuy = { duration: 900, easing: "cubic-bezier(.3,0,.2,1)", fill: "both" };
        $("i", thanh).animate([{ transform: "scaleX(0)" }, { transform: "none" }], tuy);
        $("svg", thanh).animate([{ transform: "none" }, { transform: `translateX(${thanh.clientWidth - 20}px)` }], tuy);
        const dau = performance.now(),
          dem = (t) => {
            const k = kep((t - dau) / 900, 0, 1);
            datChu(b, k < 1 ? phutChu(r.phut * (1 - (1 - k) ** 3)) : ket);
            if (k < 1) requestAnimationFrame(dem);
          };
        requestAnimationFrame(dem);
      },
      (chu) => {
        kqo.hidden = true;
        loiHop(hop)(chu.replace("Xe " + ma, ten(ma)));
      },
    );
  moHop(hop, goc);
  f.km.select();
}

/* ---------- Xóa xe */
function moXoa(ma, goc) {
  const hop = $("#hop-xoa");
  datChu($("h2", hop), `Xóa ${ten(ma)} khỏi đội xe?`);
  hop.khiGui = (nut) =>
    voiNut(
      nut,
      async () => {
        await lenh("xoa_xe", { ma });
        await dongHop(hop);
      },
      loiHop(hop),
    );
  moHop(hop, goc);
}

/* ---------- Dừng tất cả */
function moDung(goc) {
  const hop = $("#hop-dung"),
    xe = S.doi_xe.filter((x) => dangChay(x.ma)).length,
    viec = (tt?.phieu || []).filter((p) => !["xong", "da_huy"].includes(p.trang_thai)).length;
  $(".se-dung", hop).replaceChildren(
    ...[
      xe && tao("li", {}, `${xe} xe sẽ tắt máy`),
      viec && tao("li", { class: "lo" }, `${viec} việc đang dở sẽ bị hủy`),
      tao("li", {}, "Trung tâm, cứu hộ, xưởng ngừng làm việc"),
    ].filter(Boolean),
  );
  hop.khiGui = (nut) =>
    voiNut(nut, async () => {
      const r = nut.getBoundingClientRect();
      await lenh("dung_tat_ca");
      hop.close();
      manTat(r.left + r.width / 2, r.top + r.height / 2);
    });
  moHop(hop, goc);
}
const manHinhTat = $("#man-tat");
function manTat(x = innerWidth / 2, y = innerHeight / 2) {
  if (dangDung) return;
  dangDung = true;
  $$("dialog[open]").forEach((h) => h.close());
  $("#thong-bao").replaceChildren();
  manHinhTat.hidden = false;
  $("ul", manHinhTat).replaceChildren(
    // Lúc màn hình này hiện ra, vài xe có thể đã dừng rồi, nên xét cả trạng thái vừa vẽ trên thẻ.
    ...Object.entries(S.tien_trinh)
      .filter(([ma, t]) => t.chay || t.loai === "server" || (the.has(ma) && the.get(ma).muc !== "tat"))
      .map(([t]) => tao("li", { "data-ten": t }, t === "thu-nghiem" ? "Tự kiểm tra" : ten(t))),
  );
  if (hieuUng)
    manHinhTat.animate([{ clipPath: `circle(0 at ${x}px ${y}px)` }, { clipPath: `circle(150vmax at ${x}px ${y}px)` }], {
      duration: 700,
      easing: "cubic-bezier(.6,0,.2,1)",
    });
}
function veManTat() {
  const ds = $$("li", manHinhTat);
  let con = 0;
  for (const li of ds) {
    const chay = dangChay(li.dataset.ten);
    con += chay;
    li.classList.toggle("da", !chay);
  }
  $(".nhip-tim .chay", manHinhTat)
    .getAnimations()
    .forEach((a) => a.updatePlaybackRate(kep(con / ds.length, 0.3, 1))); // nhịp chậm dần theo số bộ phận còn chạy
  if (!con) hetHan();
}
function hetHan() {
  $$("li", manHinhTat).forEach((li) => li.classList.add("da"));
  manHinhTat.classList.add("het");
  datChu($("h2", manHinhTat), "Đã dừng tất cả");
  nguonTin.close();
}

/* ---------- Tự kiểm tra */
let daBao = true;
function veKiemTra() {
  const hop = $("#hop-kiem-tra"),
    t = S.tien_trinh["thu-nghiem"],
    ds = t.nhat_ky.map((d) => d.match(/^\[(ĐẠT|KHÔNG ĐẠT)\] \d+\. (.*?)(?: \| (.*))?$/)).filter(Boolean);
  const tong = Number(t.nhat_ky.join("\n").match(/Tổng số bước: (\d+)/)?.[1] || 0),
    ket = t.nhat_ky.join("\n").match(/Đạt (\d+)\/(\d+)/),
    ol = $("ol", hop),
    nut = $(".xac-nhan", hop);
  if (!t.chay && !daBao && ket) {
    daBao = true;
    const tot = ket[1] === ket[2];
    if (!hop.open)
      bao(`Tự kiểm tra xong: đạt ${ket[1]}/${ket[2]} bước`, {
        loai: tot ? "" : "do",
        hinh: tot ? "xong" : "canh-bao",
        lau: 7,
      });
  }
  if (!hop.open) return;
  hop.classList.toggle("dang-thu", t.chay);
  $(".chay-thu i", hop).style.width = (ket ? 100 : tong ? (100 * ds.length) / (tong + 1) : t.chay ? 3 : 0) + "%";
  if (ol.children.length > ds.length) ol.replaceChildren();
  for (const [, dat, noiDung, chiTiet] of ds.slice(ol.children.length)) {
    ol.append(
      tao(
        "li",
        { class: dat === "ĐẠT" ? "" : "hong" },
        bt(dat === "ĐẠT" ? "xong" : "dong"),
        tao("span", {}, noiDung, chiTiet ? tao("small", {}, chiTiet) : null),
      ),
    );
    ol.scrollTop = ol.scrollHeight;
  }
  datChu(
    $(".tong", hop),
    ket && !t.chay
      ? `Đạt ${ket[1]}/${ket[2]} bước`
      : t.chay
        ? ds.length < tong
          ? `Đang làm bước ${ds.length + 1}/${tong || "..."}`
          : "Đang đo tốc độ..."
        : "",
  );
  nut.disabled = t.chay;
  datChu(nut, t.chay ? "Đang chạy" : ds.length ? "Chạy lại" : "Bắt đầu");
}
$("#hop-kiem-tra").khiGui = (nut) => {
  daBao = false;
  voiNut(nut, () => lenh("tu_kiem_tra"));
};

/* ---------- Nút ở đầu trang */
$("#n-them").onclick = $("#n-them-dau").onclick = (e) => moXe(e.currentTarget);
$("#n-tin").onclick = (e) => moTin(null, e.currentTarget);
$("#n-dung").onclick = (e) => moDung(e.currentTarget);
$("#n-dung-lai").onclick = (e) => voiNut(e.currentTarget, () => lenh("dung_lai_doi_xe"));
const datGiaLap = (v) => {
  nho.dat("gia-lap", v);
  document.body.classList.toggle("khong-gia-lap", !v);
};
datGiaLap(nho.lay("gia-lap") ?? true);
$("#n-cong-cu").onclick = (e) =>
  moMenu(e.currentTarget, [
    {
      hinh: "nhip",
      chu: "Tự kiểm tra hệ thống",
      lam: (g) => {
        moHop($("#hop-kiem-tra"), g);
        veKiemTra();
      },
    },
    { hinh: "huong-dan", chu: "Hướng dẫn nhanh", lam: (g) => moHop($("#hop-huong-dan"), g) },
    {
      hinh: "bo-cuc",
      chu: "Đưa các bảng về cỡ mặc định",
      lam: () => {
        datKichThuoc("cot", CO.cot.goc);
        datKichThuoc("cao", CO.cao.goc);
      },
    },
    {
      hinh: "mat",
      chu: nho.lay("gia-lap") === false ? "Hiện nút giả lập" : "Ẩn nút giả lập",
      lam: () => datGiaLap(nho.lay("gia-lap") === false),
    },
    { hinh: "hieu-ung", chu: hieuUng ? "Tắt hiệu ứng" : "Bật hiệu ứng", lam: () => datHieuUng(!hieuUng) },
    {
      hinh: "mo-ngoai",
      chu: "Mở trang chỉ xem",
      lam: () => window.open(`http://${location.hostname}:${DM.cong_web}/`, "_blank", "noopener"),
    },
    "Nhịp Xe " + DM.phien_ban,
  ]);

/* ================================================================ Giờ mô phỏng và màu trời */
const TROI = [
  [0, "#0a1315", "#14262b"],
  [5, "#0a1315", "#14262b"],
  [6.2, "#2c3b4b", "#8d6b4d"],
  [8, "#28586a", "#5d949e"],
  [16.5, "#28586a", "#5d949e"],
  [18, "#343a52", "#96614b"],
  [19.5, "#0a1315", "#14262b"],
  [24, "#0a1315", "#14262b"],
];
const tron = (a, b, k) =>
  "#" +
  [1, 3, 5]
    .map((i) =>
      Math.round(parseInt(a.substr(i, 2), 16) * (1 - k) + parseInt(b.substr(i, 2), 16) * k)
        .toString(16)
        .padStart(2, "0"),
    )
    .join("");
function veGio() {
  const luc = Date.now() / 1000,
    h = (phutMoPhong(luc) / 60) % 24,
    i = TROI.findIndex((t) => t[0] > h),
    a = TROI[i - 1],
    b = TROI[i],
    k = (h - a[0]) / (b[0] - a[0]);
  datChu($("#gio"), gio(luc));
  const g = document.documentElement.style;
  g.setProperty("--troi1", tron(a[1], b[1], k));
  g.setProperty("--troi2", tron(a[2], b[2], k));
  document.body.classList.toggle("toi-troi", h < 6.3 || h > 18);
}

/* ================================================================ Nhận ảnh chụp trạng thái */
function capNhat(s) {
  S = s;
  if (s.trung_tam) tt = s.trung_tam;
  if (s.dang_dung) manTat();
  if (dangDung) {
    veManTat();
    return;
  }
  for (const [ma, t] of the)
    if (!xeTheoMa(ma)) {
      the.delete(ma);
      if (hieuUng)
        t.e
          .animate([{}, { transform: "scale(.85)", opacity: 0 }], { duration: 260, easing: "ease-in" })
          .finished.finally(() => t.e.remove());
      else t.e.remove();
    }
  for (const x of s.doi_xe)
    if (!the.has(x.ma)) {
      const t = new TheXe(x.ma);
      the.set(x.ma, t);
      const sau = [...the.keys()].filter((m) => m > x.ma).sort()[0];
      $("#luoi-xe").insertBefore(t.e, sau ? the.get(sau).e : null);
      if (hieuUng)
        t.e.animate(
          [
            { transform: "translateY(26px) scale(.93)", opacity: 0 },
            { transform: "none", opacity: 1 },
          ],
          { duration: 460, easing: "cubic-bezier(.2,.9,.25,1.12)" },
        );
    }
  $("#chua-co-xe").hidden = !!s.doi_xe.length;
  $("#n-dung-lai").hidden = !s.so_xe_cu;
  datChu($("#n-dung-lai span"), `Dùng lại ${s.so_xe_cu} xe của lần trước`);
  the.forEach((t) => t.ve());
  if (theMoi && the.has(theMoi)) {
    toiThe(theMoi);
    theMoi = null;
  }
  if ($("#hop-dich-vu").open) $("#hop-dich-vu").lamMoi();
  veBanDo();
  veCanLam();
  veBoPhan();
  veHoatDong();
  veKiemTra();
  if (s.trung_tam) phatSuKien(s.trung_tam.su_kien);
  else if (!dangChay("trung-tam") && dieuKien() && Date.now() - lucUdp > 1000) {
    // xe vẫn gửi số liệu mà không biết gói bị mất
    lucUdp = Date.now();
    s.doi_xe.filter((x) => dangChay(x.ma)).forEach((x) => PHAT.udp_mat({ tu: x.ma }));
  }
}

let nguonTin = null;
// Một vòng lặp vẽ chung cho mọi thẻ. Tab bị ẩn thì trình duyệt tự ngừng gọi.
let lucTruoc = 0;
function veKhungHinh(luc) {
  const dt = Math.min(0.1, (luc - lucTruoc) / 1000);
  lucTruoc = luc;
  if (hieuUng) the.forEach((t) => t.tien(dt));
  requestAnimationFrame(veKhungHinh);
}

async function batDau() {
  datHieuUng(hieuUng);
  DM = await (await fetch("/api/danh-muc")).json();
  noi("Bắt đầu", "Mỗi tin giữa xe, trung tâm, cứu hộ và xưởng sẽ chạy trên sơ đồ này.");
  veGio();
  setInterval(veGio, 250);
  requestAnimationFrame(veKhungHinh);
  nguonTin = new EventSource("/su-kien");
  nguonTin.onmessage = (e) => capNhat(JSON.parse(e.data));
  nguonTin.onopen = async () => {
    $("#mat-ket-noi").hidden = true;
    const moi = await (await fetch("/api/danh-muc")).json();
    if (moi.goc !== DM.goc) location.reload();
  };
  nguonTin.onerror = () => {
    if (dangDung) hetHan();
    else $("#mat-ket-noi").hidden = false;
  };
}
batDau();
