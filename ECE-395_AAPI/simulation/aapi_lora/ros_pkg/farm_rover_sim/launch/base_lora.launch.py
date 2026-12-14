"""BASE (laptop): static TF + base_station_node (CSV + markers) + LoRa bridge + RViz.

ros2 launch farm_rover_sim base_lora.launch.py port:=/dev/ttyUSB0
(Windows: port:=COM3)  Optional: rviz_config:=/path/to/farm_view.rviz
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def _rviz(context):
    cfg = LaunchConfiguration('rviz_config').perform(context)
    if not cfg:
        share = get_package_share_directory('farm_rover_sim')
        for cand in ('rviz/farm_view.rviz', 'config/farm_view.rviz', 'farm_view.rviz'):
            if os.path.exists(os.path.join(share, cand)):
                cfg = os.path.join(share, cand)
                break
    args = ['-d', cfg] if cfg and os.path.exists(cfg) else []
    return [Node(package='rviz2', executable='rviz2', arguments=args, output='screen')]


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('port', default_value='/dev/ttyUSB0'),
        DeclareLaunchArgument('rviz_config', default_value=''),
        Node(package='tf2_ros', executable='static_transform_publisher',
             arguments=['0', '0', '0', '0', '0', '0', 'map', 'base_link']),
        Node(package='farm_rover_sim', executable='base_station_node',
             name='base_station_node', output='screen'),
        Node(package='farm_rover_sim', executable='base_bridge_node',
             name='base_bridge_node', output='screen',
             parameters=[{'port': LaunchConfiguration('port')}]),
        OpaqueFunction(function=_rviz),
    ])
