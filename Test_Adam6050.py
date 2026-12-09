"""ADAM-6050: select DO1-DO5; pressing DI7 acts like typing 0.

Requires the PyModbus 3.10+ API (device_id keyword).
Button setting: released DI7 reads 0; pressed DI7 reads 1.
For a button that reads 0 when pressed, set DI7_PRESSED_STATE = False.
DI7 must be configured as a normal digital input in the ADAM utility.
"""

from queue import Empty, Queue
from threading import Thread

from pymodbus.client import ModbusTcpClient

IP = "10.0.0.1"
PORT = 502
DEVICE_ID = 1
TIMEOUT = 3

# ADAM-6050 Modbus coil offsets (zero-based).
# Control DO1-DO5, matching the original script.
DO = {
    1: 17,
    2: 18,
    3: 19,
    4: 20,
    5: 21,
}

DI7_ADDRESS = 7  # DI7: manual reference 00008 -> offset 7
DI7_PRESSED_STATE = True  # Released = 0; pressed = 1
POLL_INTERVAL = 0.05  # Seconds between idle polls, plus Modbus response time


def check_response(result, operation):
    if result is None or result.isError():
        raise RuntimeError(f"{operation}: {result}")


def set_do(client, channel, state):
    result = client.write_coil(
        address=DO[channel],
        value=state,
        device_id=DEVICE_ID,
    )
    check_response(result, f"DO{channel}")


def all_off(client):
    """Attempt every output, even if an earlier OFF request fails."""
    errors = []
    for channel in DO:
        try:
            set_do(client, channel, False)
        except Exception as error:
            errors.append(f"DO{channel}: {error}")
    if errors:
        raise RuntimeError("OFF not confirmed for " + "; ".join(errors))


def read_di7_pressed(client):
    # ADAM-6050 exposes DI values in the 0X coil table (function code 01).
    result = client.read_coils(
        address=DI7_ADDRESS,
        count=1,
        device_id=DEVICE_ID,
    )
    check_response(result, "Read DI7")
    if not getattr(result, "bits", None):
        raise RuntimeError("Read DI7: response contains no input bits")
    return bool(result.bits[0]) == DI7_PRESSED_STATE


def console_reader(commands):
    """Only read the keyboard here; all Modbus I/O stays in the main thread."""
    while True:
        try:
            command = input("\nSelect DO (1-5), 0=OFF, q=Quit: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            commands.put("q")
            return
        commands.put(command)
        if command == "q":
            return


def main():
    client = ModbusTcpClient(IP, port=PORT, timeout=TIMEOUT)
    commands = Queue()
    connected = False
    exit_code = 0
    previous_di7 = False

    try:
        connected = client.connect()
        if not connected:
            print("Connection failed")
            return 1

        print("Connected to ADAM-6050")
        print("Press DI7 to send command 0 (all outputs OFF).")
        Thread(target=console_reader, args=(commands,), daemon=True).start()

        while True:
            di7_pressed = read_di7_pressed(client)
            if di7_pressed and not previous_di7:
                # One command per press; holding the button does not repeat it.
                commands.put("0")
                print("\nDI7 pressed -> command 0", flush=True)
            previous_di7 = di7_pressed

            # input() runs elsewhere, so DI7 is still polled when nobody types.
            try:
                command = commands.get(timeout=POLL_INTERVAL)
            except Empty:
                continue

            if command == "q":
                break
            elif command == "0":
                all_off(client)
                print("All outputs OFF (DO1-DO5)", flush=True)
            elif command in ("1", "2", "3", "4", "5"):
                channel = int(command)
                all_off(client)

                set_do(client, channel, True)
                print(f"DO{channel} ON", flush=True)
            else:
                print("Invalid input", flush=True)

    except KeyboardInterrupt:
        print("\nStopping...")
    except Exception as error:
        # Communication errors stop the loop and run the OFF cleanup below.
        print("\nError:", error)
        exit_code = 1
    finally:
        try:
            if connected:
                all_off(client)
                print("All outputs OFF (DO1-DO5)")
        except Exception as error:
            print("Could not confirm all outputs OFF:", error)
            exit_code = 1
        finally:
            client.close()
            print("Disconnected")

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
