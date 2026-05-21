#!/usr/bin/env python3
import pysoem
import time
import sys
import threading
import os


class GL9086Fast:
    def __init__(self):
        self.master = None
        self.slave = None
        self.outputs = [0] * 80
        self.cache = [0] * 10
        self.running = False
        self.write_thread = None

        self.byte_map = [
            (0x7060, 1), (0x7060, 2),
            (0x7080, 1), (0x7080, 2),
            (0x70a0, 1), (0x70a0, 2),
            (0x70c0, 1), (0x70c0, 2),
            (0x70f0, 1), (0x70f0, 2),
        ]

    def connect(self):
        if os.geteuid() != 0:
            print("Запустите с sudo!")
            return False

        adapters = pysoem.find_adapters()
        if not adapters:
            print("Нет интерфейсов!")
            return False

        print("\nДоступные интерфейсы:")
        for i, ad in enumerate(adapters):
            name = ad.name.decode() if isinstance(ad.name, bytes) else ad.name
            print(f"  [{i}] {name}")

        # Выбор интерфейса
        while True:
            try:
                choice = int(input("\nВыберите номер интерфейса: "))
                if 0 <= choice < len(adapters):
                    adapter = adapters[choice]
                    break
            except:
                pass
            print("Неверный выбор!")

        self.master = pysoem.Master()
        self.master.open(adapter.name)

        if self.master.config_init() == 0:
            print("Устройства не найдены!")
            return False

        if len(self.master.slaves) == 0:
            print("Нет ведомых устройств!")
            return False

        self.slave = self.master.slaves[0]
        print(f"\nПодключено: {self.slave.name}")

        # Переход в SAFEOP
        self.master.state = pysoem.PREOP_STATE
        self.master.write_state()
        time.sleep(0.3)

        self.master.state = pysoem.SAFEOP_STATE
        self.master.write_state()
        time.sleep(0.3)

        # Читаем текущие состояния
        for i, (idx, sub) in enumerate(self.byte_map):
            try:
                data = self.slave.sdo_read(idx, sub)
                self.cache[i] = int.from_bytes(data, 'little')
            except:
                self.cache[i] = 0

        # Запускаем фоновую запись
        self.running = True
        self.write_thread = threading.Thread(target=self._write_loop, daemon=True)
        self.write_thread.start()

        return True

    def _write_loop(self):
        while self.running:
            new_bytes = [0] * 10
            for i in range(80):
                if self.outputs[i]:
                    new_bytes[i // 8] |= (1 << (i % 8))

            for i in range(10):
                if new_bytes[i] != self.cache[i]:
                    idx, sub = self.byte_map[i]
                    self.slave.sdo_write(idx, sub, bytes([new_bytes[i]]))
                    self.cache[i] = new_bytes[i]

            time.sleep(0.002)

    def set_array(self, arr):
        if len(arr) != 80:
            print(f"Ошибка: нужно 80 значений, получено {len(arr)}")
            return
        for i in range(80):
            self.outputs[i] = 1 if arr[i] else 0
        print(f"Установлено: {sum(self.outputs)} выходов включено")

    def disconnect(self):
        self.running = False
        if self.write_thread:
            self.write_thread.join(timeout=1)
        if self.master:
            for i in range(80):
                self.outputs[i] = 0
            # Последняя запись
            new_bytes = [0] * 10
            for i in range(10):
                if new_bytes[i] != self.cache[i]:
                    idx, sub = self.byte_map[i]
                    self.slave.sdo_write(idx, sub, bytes([new_bytes[i]]))
                    self.cache[i] = new_bytes[i]
            self.master.state = pysoem.INIT_STATE
            self.master.write_state()
            self.master.close()


def parse_array(s):
    s = s.strip().strip('[]')
    parts = s.replace(',', ' ').split()
    if len(parts) != 80:
        print(f"Ошибка: нужно 80 чисел, получено {len(parts)}")
        return None
    result = []
    for p in parts:
        try:
            v = int(p)
            if v not in (0, 1):
                print("Ошибка: только 0 или 1")
                return None
            result.append(v)
        except:
            print(f"Ошибка: '{p}' не число")
            return None
    return result


def main():
    gl = GL9086Fast()

    if not gl.connect():
        sys.exit(1)

    print("\nВводите массив из 80 чисел (0 или 1) через пробел")
    print("Пример: 1 0 1 0 1 0 ... (80 чисел)")
    print("Для выхода: exit\n")

    while True:
        cmd = input("> ").strip()
        if cmd.lower() == 'exit':
            break

        arr = parse_array(cmd)
        if arr:
            gl.set_array(arr)

    gl.disconnect()
    print("Выход")


if __name__ == "__main__":
    main()