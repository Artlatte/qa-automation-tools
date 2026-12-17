# -*- coding: utf-8 -*-
"""SoftAutoTest 内置演示被测系统：星云商城（Nebula Mall）。

标准库实现（零第三方依赖）：
  * 静态前端  GET /                     -> static/index.html
  * 健康检查  GET /api/health           -> {"status": "ok"}
  * REST API  POST /api/login           登录换取 Token
              GET  /api/products        商品查询（keyword）
              GET  /api/cart            购物车
              POST /api/cart/items      加入购物车
              PUT  /api/cart/items/<id> 修改数量
              DELETE /api/cart/items/<id> 移除
              POST /api/orders          提交订单
              GET  /api/orders          订单列表
              GET  /api/orders/<id>     订单详情
存储：每个服务器实例使用独立的 SQLite 数据库文件（默认自动创建在临时目录），
因此既支持「每条用例一个干净实例」的隔离回归，也支持测试用例通过 SQL 直接
校验订单、订单明细、购物车等落库数据（UI / API / DB 三层闭环）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import sqlite3
import tempfile
import threading
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
RUNTIME_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "reports", ".runtime")

PRODUCTS = [
    {"id": 1, "name": "星能机械键盘", "desc": "98 键热插拔 · 星云轴体", "price": 299.0, "icon": "键", "tone": "violet"},
    {"id": 2, "name": "云感无线鼠标", "desc": "轻量化 58g · 三模连接", "price": 129.0, "icon": "鼠", "tone": "cyan"},
    {"id": 3, "name": "极光 27 英寸显示器", "desc": "2K 180Hz · 广色域", "price": 1899.0, "icon": "屏", "tone": "magenta"},
    {"id": 4, "name": "星环降噪耳机", "desc": "主动降噪 · 40h 续航", "price": 399.0, "icon": "耳", "tone": "amber"},
    {"id": 5, "name": "星云桌面氛围灯", "desc": "RGB 律动 · App 控制", "price": 89.0, "icon": "灯", "tone": "rose"},
    {"id": 6, "name": "极客机械轴体套装", "desc": "35 颗装 · 线性手感", "price": 159.0, "icon": "轴", "tone": "emerald"},
]
USERS = {
    "admin": {"password": "admin123", "nickname": "测试管理员"},
    "tester": {"password": "123456", "nickname": "测试员"},
}

SCHEMA_SQL = """
CREATE TABLE users (
    username TEXT PRIMARY KEY,
    password TEXT NOT NULL,
    nickname TEXT NOT NULL
);
CREATE TABLE products (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    price REAL NOT NULL,
    icon TEXT NOT NULL,
    tone TEXT NOT NULL
);
CREATE TABLE tokens (
    token TEXT PRIMARY KEY,
    username TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE cart_items (
    username TEXT NOT NULL,
    product_id INTEGER NOT NULL,
    qty INTEGER NOT NULL,
    PRIMARY KEY (username, product_id)
);
CREATE TABLE orders (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL,
    receiver TEXT NOT NULL,
    phone TEXT NOT NULL,
    address TEXT NOT NULL,
    total REAL NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE order_items (
    order_id TEXT NOT NULL,
    product_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    price REAL NOT NULL,
    qty INTEGER NOT NULL,
    subtotal REAL NOT NULL,
    PRIMARY KEY (order_id, product_id)
);
"""


class DemoStore:
    """SQLite 存储层：所有业务数据落库，线程内通过 RLock 串行化写操作。"""

    def __init__(self, db_path: str | None = None):
        self._tmpdir = None
        if db_path is None:
            os.makedirs(RUNTIME_DIR, exist_ok=True)
            self._tmpdir = tempfile.mkdtemp(prefix="case_", dir=RUNTIME_DIR)
            db_path = os.path.join(self._tmpdir, "nebula.db")
        db_path = os.path.abspath(db_path)
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.db_path = db_path
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._seq = 0
        self._init_db()

    def _init_db(self):
        with self.lock:
            self.conn.executescript(SCHEMA_SQL)
            self.conn.executemany(
                "INSERT INTO users(username, password, nickname) VALUES (?, ?, ?)",
                [(u, d["password"], d["nickname"]) for u, d in USERS.items()],
            )
            self.conn.executemany(
                "INSERT INTO products(id, name, description, price, icon, tone) VALUES (?, ?, ?, ?, ?, ?)",
                [(p["id"], p["name"], p["desc"], p["price"], p["icon"], p["tone"]) for p in PRODUCTS],
            )
            self.conn.commit()

    def close(self):
        with self.lock:
            try:
                self.conn.close()
            except Exception:  # noqa: BLE001
                pass
        if self._tmpdir:
            shutil.rmtree(self._tmpdir, ignore_errors=True)

    # ---------------- 账号 / Token ----------------
    def login(self, username: str, password: str) -> dict | None:
        with self.lock:
            row = self.conn.execute(
                "SELECT username, password, nickname FROM users WHERE username = ?", (username,)
            ).fetchone()
            if not row or row["password"] != password:
                return None
            token = secrets.token_hex(8)
            self.conn.execute(
                "INSERT INTO tokens(token, username, created_at) VALUES (?, ?, ?)",
                (token, username, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            )
            self.conn.commit()
            return {"token": token, "username": row["username"], "nickname": row["nickname"]}

    def user_for_token(self, token: str) -> str | None:
        with self.lock:
            row = self.conn.execute("SELECT username FROM tokens WHERE token = ?", (token,)).fetchone()
            return row["username"] if row else None

    # ---------------- 商品 ----------------
    def list_products(self, keyword: str = "") -> list[dict]:
        sql = 'SELECT id, name, description AS "desc", price, icon, tone FROM products'
        args: tuple = ()
        if keyword:
            kw = f"%{keyword.lower()}%"
            sql += " WHERE lower(name) LIKE ? OR lower(description) LIKE ?"
            args = (kw, kw)
        sql += " ORDER BY id"
        with self.lock:
            rows = self.conn.execute(sql, args).fetchall()
            return [dict(r) for r in rows]

    def product(self, pid: int) -> dict | None:
        with self.lock:
            row = self.conn.execute(
                'SELECT id, name, description AS "desc", price, icon, tone FROM products WHERE id = ?', (pid,)
            ).fetchone()
            return dict(row) if row else None

    # ---------------- 购物车 ----------------
    def cart_qty(self, username: str, pid: int) -> int:
        with self.lock:
            row = self.conn.execute(
                "SELECT qty FROM cart_items WHERE username = ? AND product_id = ?", (username, pid)
            ).fetchone()
            return int(row["qty"]) if row else 0

    def set_cart_qty(self, username: str, pid: int, qty: int):
        with self.lock:
            self.conn.execute(
                "INSERT INTO cart_items(username, product_id, qty) VALUES (?, ?, ?) "
                "ON CONFLICT(username, product_id) DO UPDATE SET qty = excluded.qty",
                (username, pid, qty),
            )
            self.conn.commit()

    def remove_cart_item(self, username: str, pid: int):
        with self.lock:
            self.conn.execute("DELETE FROM cart_items WHERE username = ? AND product_id = ?", (username, pid))
            self.conn.commit()

    def cart_detail(self, username: str) -> dict:
        with self.lock:
            rows = self.conn.execute(
                "SELECT p.id, p.name, p.price, ci.qty, p.icon, p.tone "
                "FROM cart_items ci JOIN products p ON p.id = ci.product_id "
                "WHERE ci.username = ? ORDER BY p.id",
                (username,),
            ).fetchall()
            items = []
            for r in rows:
                item = dict(r)
                item["subtotal"] = round(item["price"] * item["qty"], 2)
                items.append(item)
            return {"items": items, "total": round(sum(i["subtotal"] for i in items), 2),
                    "count": sum(i["qty"] for i in items)}

    # ---------------- 订单 ----------------
    def new_order_id(self) -> str:
        self._seq += 1
        return f"XY{datetime.now().strftime('%Y%m%d%H%M%S')}{self._seq:03d}"

    def create_order(self, username: str, receiver: str, phone: str, address: str) -> dict:
        with self.lock:
            detail = self.cart_detail(username)
            oid = self.new_order_id()
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self.conn.execute(
                "INSERT INTO orders(id, username, receiver, phone, address, total, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (oid, username, receiver, phone, address, detail["total"], "已支付", now),
            )
            for it in detail["items"]:
                self.conn.execute(
                    "INSERT INTO order_items(order_id, product_id, name, price, qty, subtotal) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (oid, it["id"], it["name"], it["price"], it["qty"], it["subtotal"]),
                )
            self.conn.execute("DELETE FROM cart_items WHERE username = ?", (username,))
            self.conn.commit()
            return self.get_order(oid)

    def get_order(self, oid: str) -> dict | None:
        with self.lock:
            row = self.conn.execute(
                "SELECT id, receiver, phone, address, total, status, created_at FROM orders WHERE id = ?", (oid,)
            ).fetchone()
            if not row:
                return None
            order = dict(row)
            items = self.conn.execute(
                "SELECT product_id AS id, name, price, qty, subtotal FROM order_items "
                "WHERE order_id = ? ORDER BY product_id", (oid,)
            ).fetchall()
            order["items"] = [dict(i) for i in items]
            return order

    def list_orders(self) -> list[dict]:
        with self.lock:
            ids = [r["id"] for r in self.conn.execute("SELECT id FROM orders ORDER BY created_at, id").fetchall()]
            return [self.get_order(oid) for oid in ids]


class DemoHandler(BaseHTTPRequestHandler):
    store: DemoStore = None  # type: ignore[assignment]
    server_version = "NebulaDemo/1.1"
    protocol_version = "HTTP/1.1"

    # ---------- 基础设施 ----------
    def log_message(self, fmt, *args):  # noqa: A003
        if getattr(self.server, "verbose", False):
            super().log_message(fmt, *args)

    def _headers(self, status: int, content_type: str, length: int):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.end_headers()

    def _json(self, status: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._headers(status, "application/json; charset=utf-8", len(body))
        self.wfile.write(body)

    def _error(self, status: int, message: str):
        self._json(status, {"error": message})

    def _body(self) -> dict | None:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0:
            return {}
        if length > 1_000_000:
            return None
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def _auth_user(self) -> str | None:
        auth = self.headers.get("Authorization") or ""
        if not auth.startswith("Bearer "):
            return None
        return self.store.user_for_token(auth[7:].strip())

    def _path(self):
        parsed = urlparse(self.path)
        return unquote(parsed.path), parse_qs(parsed.query)

    def _require_auth(self) -> str | None:
        user = self._auth_user()
        if not user:
            self._error(401, "未登录或登录已过期")
        return user

    # ---------- HTTP 方法 ----------
    def do_OPTIONS(self):  # noqa: N802
        self._headers(204, "text/plain", 0)

    def do_GET(self):  # noqa: N802
        path, query = self._path()
        if path in ("/", "/index.html"):
            return self._serve_index()
        if path == "/api/health":
            return self._json(200, {"status": "ok", "service": "nebula-mall"})
        if path == "/api/products":
            keyword = (query.get("keyword") or [""])[0].strip()
            items = self.store.list_products(keyword)
            return self._json(200, {"items": items, "total": len(items), "keyword": keyword.lower()})
        if path == "/api/cart":
            user = self._require_auth()
            if not user:
                return
            return self._json(200, self.store.cart_detail(user))
        if path.startswith("/api/orders/"):
            user = self._require_auth()
            if not user:
                return
            order = self.store.get_order(path[len("/api/orders/"):])
            if not order:
                return self._error(404, "订单不存在")
            return self._json(200, order)
        if path == "/api/orders":
            user = self._require_auth()
            if not user:
                return
            orders = self.store.list_orders()
            return self._json(200, {"items": orders, "total": len(orders)})
        self._error(404, f"接口或页面不存在：{path}")

    def do_POST(self):  # noqa: N802
        path, _ = self._path()
        data = self._body()
        if data is None:
            return self._error(400, "请求体不是合法的 JSON 对象")
        if path == "/api/login":
            return self._login(data)
        if path == "/api/cart/items":
            return self._cart_add(data)
        if path == "/api/orders":
            return self._order_create(data)
        self._error(404, f"接口不存在：POST {path}")

    def do_PUT(self):  # noqa: N802
        path, _ = self._path()
        m = re.fullmatch(r"/api/cart/items/(\d+)", path)
        if not m:
            return self._error(404, f"接口不存在：PUT {path}")
        data = self._body()
        if data is None:
            return self._error(400, "请求体不是合法的 JSON 对象")
        return self._cart_update(int(m.group(1)), data)

    def do_DELETE(self):  # noqa: N802
        path, _ = self._path()
        m = re.fullmatch(r"/api/cart/items/(\d+)", path)
        if not m:
            return self._error(404, f"接口不存在：DELETE {path}")
        user = self._require_auth()
        if not user:
            return
        self.store.remove_cart_item(user, int(m.group(1)))
        return self._json(200, self.store.cart_detail(user))

    # ---------- 接口实现 ----------
    def _serve_index(self):
        file = os.path.join(STATIC_DIR, "index.html")
        try:
            with open(file, "rb") as f:
                body = f.read()
        except OSError:
            return self._error(500, "演示站点前端文件缺失：static/index.html")
        self._headers(200, "text/html; charset=utf-8", len(body))
        self.wfile.write(body)

    def _login(self, data: dict):
        username = str(data.get("username") or "").strip()
        password = str(data.get("password") or "")
        if not username or not password:
            return self._error(400, "请输入用户名和密码")
        result = self.store.login(username, password)
        if not result:
            return self._error(401, "用户名或密码错误")
        return self._json(200, result)

    def _cart_add(self, data: dict):
        user = self._require_auth()
        if not user:
            return
        try:
            pid = int(data.get("productId"))
        except (TypeError, ValueError):
            return self._error(400, "productId 必须为数字")
        try:
            qty = int(data.get("qty", 1))
        except (TypeError, ValueError):
            return self._error(400, "qty 必须为数字")
        if qty < 1:
            return self._error(400, "数量必须大于 0")
        with self.store.lock:
            if not self.store.product(pid):
                return self._error(404, "商品不存在")
            new_qty = self.store.cart_qty(user, pid) + qty
            if new_qty > 99:
                return self._error(400, "单件商品数量不能超过 99")
            self.store.set_cart_qty(user, pid, new_qty)
            return self._json(200, self.store.cart_detail(user))

    def _cart_update(self, pid: int, data: dict):
        user = self._require_auth()
        if not user:
            return
        try:
            qty = int(data.get("qty"))
        except (TypeError, ValueError):
            return self._error(400, "qty 必须为数字")
        if qty < 1:
            return self._error(400, "数量必须大于 0")
        if qty > 99:
            return self._error(400, "单件商品数量不能超过 99")
        with self.store.lock:
            if not self.store.product(pid):
                return self._error(404, "商品不存在")
            self.store.set_cart_qty(user, pid, qty)
            return self._json(200, self.store.cart_detail(user))

    def _order_create(self, data: dict):
        user = self._require_auth()
        if not user:
            return
        receiver = str(data.get("receiver") or "").strip()
        phone = str(data.get("phone") or "").strip()
        address = str(data.get("address") or "").strip()
        with self.store.lock:
            detail = self.store.cart_detail(user)
            if detail["count"] == 0:
                return self._error(400, "购物车为空，无法提交订单")
            if not receiver:
                return self._error(400, "收货人不能为空")
            if len(receiver) > 20:
                return self._error(400, "收货人姓名不能超过 20 个字")
            if not re.fullmatch(r"1[3-9]\d{9}", phone):
                return self._error(400, "请输入正确的 11 位手机号")
            if len(address) < 5:
                return self._error(400, "收货地址至少 5 个字")
            order = self.store.create_order(user, receiver, phone, address)
        return self._json(201, order)


class DemoHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 128

    def server_close(self):
        super().server_close()
        store = getattr(self, "store", None)
        if store is not None:
            store.close()


def create_server(host: str = "127.0.0.1", port: int = 0, verbose: bool = False, db_path: str | None = None):
    """创建（未启动的）演示站点服务器，返回 (server, base_url)。server.db_path 为 SQLite 文件路径。"""
    store = DemoStore(db_path=db_path)
    handler = type("BoundDemoHandler", (DemoHandler,), {"store": store})
    httpd = DemoHTTPServer((host, port), handler)
    httpd.store = store  # type: ignore[attr-defined]
    httpd.db_path = store.db_path  # type: ignore[attr-defined]
    httpd.verbose = verbose  # type: ignore[attr-defined]
    actual_port = httpd.server_address[1]
    return httpd, f"http://{host}:{actual_port}"


def start_server_in_thread(host: str = "127.0.0.1", port: int = 0, verbose: bool = False, db_path: str | None = None):
    """后台线程启动演示站点，返回 (server, base_url, thread)。退出时调用 server.shutdown() 与 server.server_close()。"""
    httpd, base_url = create_server(host, port, verbose, db_path)
    thread = threading.Thread(target=httpd.serve_forever, name="demo-site", daemon=True)
    thread.start()
    return httpd, base_url, thread


def main():
    parser = argparse.ArgumentParser(description="星云商城演示站点（SoftAutoTest 内置被测系统）")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", default=None, help="SQLite 数据库文件路径（默认在临时目录自动创建）")
    parser.add_argument("--open", action="store_true", help="启动后自动打开浏览器")
    parser.add_argument("--verbose", action="store_true", help="打印访问日志")
    args = parser.parse_args()
    httpd, base_url = create_server(args.host, args.port, args.verbose, args.db)
    print(f"星云商城演示站点已启动：{base_url}")
    print(f"SQLite 数据库：{httpd.db_path}")
    print("演示账号：admin / admin123    按 Ctrl+C 停止")
    if args.open:
        webbrowser.open(base_url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
