"""A deliberately offline demo for start_app and stop_app."""
import time


def double(number):
    return number * 2


if __name__ == "__main__":
    print("Counter ready")
    for number in range(90):
        print("Double", number, "=", double(number))
        time.sleep(1)
