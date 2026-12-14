"""ROVER (Raspberry Pi): rover_node + LoRa bridge to the ESP32 on the UART."""
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('port', default_value='/dev/serial0'),
        Node(package='farm_rover_sim', executable='lora_bridge_node',
             name='lora_bridge_node', output='screen',
             parameters=[{'port': LaunchConfiguration('port'), 'node_id': 1}]),
        Node(package='farm_rover_sim', executable='rover_node',
             name='rover_node', output='screen',
             parameters=[{'use_lora': True}]),
    ])
