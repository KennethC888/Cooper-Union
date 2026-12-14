"""ROVER side (Raspberry Pi): /rover/outbox  ->  ESP32 (UART)  ->  LoRa.

Publishes /rover/upload_ack (Bool): True once the base station has
acknowledged every packet, False if the radio link failed.
"""
import json
import time

import rclpy
import serial
from rclpy.node import Node
from std_msgs.msg import Bool, String

from farm_rover_sim.lora_link import RoverLink


class LoraBridgeNode(Node):
    def __init__(self):
        super().__init__('lora_bridge_node')
        self.declare_parameter('port', '/dev/serial0')   # Pi GPIO14/15 UART
        self.declare_parameter('baud', 115200)
        self.declare_parameter('node_id', 1)
        port = self.get_parameter('port').value
        baud = int(self.get_parameter('baud').value)
        node_id = int(self.get_parameter('node_id').value)

        try:
            ser = serial.Serial(port, baud, timeout=1.0)
        except serial.SerialException as e:
            self.get_logger().error(f'Cannot open {port}: {e}')
            raise
        time.sleep(1.5)  # let the ESP32 settle if opening the port reset it
        self.link = RoverLink(ser, node_id=node_id, log=self.get_logger().info)

        self.create_subscription(String, '/rover/outbox', self.on_outbox, 10)
        self.ack_pub = self.create_publisher(Bool, '/rover/upload_ack', 10)
        self.get_logger().info(f'LoRa bridge ready on {port} @ {baud} (node_id={node_id})')

    def on_outbox(self, msg):
        try:
            records = json.loads(msg.data)
        except json.JSONDecodeError:
            self.get_logger().error('Bad JSON on /rover/outbox')
            self.ack_pub.publish(Bool(data=False))
            return
        self.get_logger().info(f'Sending {len(records)} records over LoRa...')
        ok = self.link.send_records(records)   # blocks until ACKed or failed
        self.ack_pub.publish(Bool(data=ok))


def main(args=None):
    rclpy.init(args=args)
    node = LoraBridgeNode()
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
