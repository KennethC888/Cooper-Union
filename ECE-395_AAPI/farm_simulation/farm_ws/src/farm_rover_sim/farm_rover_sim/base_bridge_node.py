"""BASE side (laptop): base ESP32 (USB serial)  ->  /farm/upload.

The existing base_station_node subscribes to /farm/upload and writes the CSV,
so it needs no changes.
"""
import json
import time

import rclpy
import serial
from rclpy.node import Node
from std_msgs.msg import String

from farm_rover_sim.lora_link import BaseLink


class BaseBridgeNode(Node):
    def __init__(self):
        super().__init__('base_bridge_node')
        # Linux: /dev/ttyUSB0 or /dev/ttyACM0   Windows: COM3   macOS: /dev/cu.usbserial-*
        self.declare_parameter('port', '/dev/ttyUSB0')
        self.declare_parameter('baud', 115200)
        port = self.get_parameter('port').value
        baud = int(self.get_parameter('baud').value)

        try:
            ser = serial.Serial(port, baud, timeout=0.2)
        except serial.SerialException as e:
            self.get_logger().error(f'Cannot open {port}: {e}')
            raise
        time.sleep(2.0)  # opening the port resets most ESP32 boards
        ser.reset_input_buffer()
        self.link = BaseLink(ser, log=self.get_logger().warn)

        self.pub = self.create_publisher(String, '/farm/upload', 10)
        self.create_timer(0.05, self.poll)
        self.get_logger().info(f'Base bridge listening on {port} @ {baud}')

    def poll(self):
        d = self.link.poll()
        if d is None:
            return
        if d.duplicate:
            self.get_logger().info(f'Duplicate seq {d.seq} from node {d.node_id} ignored')
            return
        self.get_logger().info(
            f'LoRa rx node {d.node_id} seq {d.seq}: {len(d.records)} records '
            f'(RSSI {d.rssi} dBm, SNR {d.snr} dB)')
        self.pub.publish(String(data=json.dumps(d.records)))


def main(args=None):
    rclpy.init(args=args)
    node = BaseBridgeNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
