# -*- coding: utf-8 -*-
"""数据库连接工具：统一从这里拿连接，避免每处都写一遍账号密码"""
import pymysql
from contextlib import contextmanager
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from backend.config import Config


def get_connection():
    cfg = Config.MYSQL
    return pymysql.connect(
        host=cfg["host"], port=cfg["port"], user=cfg["user"],
        password=cfg["password"], database=cfg["database"],
        charset=cfg["charset"], cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
    )


@contextmanager
def get_cursor(commit=False):
    """
    用法：
        with get_cursor(commit=True) as cur:
            cur.execute("INSERT ...")
    commit=True 时自动提交，异常自动回滚，最后一定关闭连接。
    """
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            yield cur
        if commit:
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def query_one(sql, params=None):
    with get_cursor() as cur:
        cur.execute(sql, params or ())
        return cur.fetchone()


def query_all(sql, params=None):
    with get_cursor() as cur:
        cur.execute(sql, params or ())
        return cur.fetchall()


def execute(sql, params=None):
    """执行写操作，返回自增主键"""
    with get_cursor(commit=True) as cur:
        cur.execute(sql, params or ())
        return cur.lastrowid
