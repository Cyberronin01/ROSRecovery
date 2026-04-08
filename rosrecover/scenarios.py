"""
ROS2 buggy node scenarios for ROSRecover — v2 (10 scenarios, multi-bug).
Each scenario has 2-3 injected bugs. Agent must find and fix all of them.
"""

SCENARIOS = [
    # ── 1. Wrong topic + missing logger ───────────────────────────────────────
    {
        "id": 0,
        "description": "Odometry publisher: wrong topic name + missing logger message",
        "difficulty": "easy",
        "node_code": """\
import rclpy
from rclpy.node import Node
from nav_msgs.msg import Odometry


class OdomPublisher(Node):
    def __init__(self):
        super().__init__('odom_publisher')
        self.publisher_ = self.create_publisher(Odometry, '/odometry_data', 10)
        self.timer = self.create_timer(0.1, self.publish_odom)

    def publish_odom(self):
        msg = Odometry()
        msg.header.frame_id = 'odom'
        msg.child_frame_id = 'base_link'
        self.publisher_.publish(msg)


def main(args=None):
    rclpy.init(args=args)
    node = OdomPublisher()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()
""",
        "test_code": """\
def test_correct_topic_name():
    with open('node.py', 'r') as f:
        source = f.read()
    if "create_publisher(Odometry, '/odom'" in source or 'create_publisher(Odometry, "/odom"' in source:
        return True, "PASS: Topic '/odom' found in create_publisher"
    return False, "FAIL: create_publisher should use '/odom', not '/odometry_data'"

def test_logger_in_init():
    with open('node.py', 'r') as f:
        source = f.read()
    init_body = source.split('def __init__')[1].split('def ')[0]
    if 'get_logger' in init_body and 'info' in init_body:
        return True, "PASS: Logger called in __init__"
    return False, "FAIL: Add self.get_logger().info(...) in __init__ to confirm node started"

def test_message_type():
    with open('node.py', 'r') as f:
        source = f.read()
    if 'from nav_msgs.msg import Odometry' in source:
        return True, "PASS: Correct message type imported"
    return False, "FAIL: Missing nav_msgs.msg Odometry import"

TESTS = [test_correct_topic_name, test_logger_in_init, test_message_type]
""",
        "bugs": [
            "Wrong topic: '/odometry_data' should be '/odom'",
            "Missing self.get_logger().info() call in __init__"
        ]
    },

    # ── 2. LaserScan: wrong QoS + empty callback + wrong import ───────────────
    {
        "id": 1,
        "description": "Laser scan subscriber: wrong QoS, empty callback, missing correct import",
        "difficulty": "medium",
        "node_code": """\
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import LaserScan
from rclpy.qos import qos_profile_default


class ScanSubscriber(Node):
    def __init__(self):
        super().__init__('scan_subscriber')
        self.subscription = self.create_subscription(
            LaserScan,
            '/scan',
            self.scan_callback,
            qos_profile_default
        )

    def scan_callback(self, msg):
        pass


def main(args=None):
    rclpy.init(args=args)
    node = ScanSubscriber()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()
""",
        "test_code": """\
def test_correct_qos():
    with open('node.py', 'r') as f:
        source = f.read()
    if 'qos_profile_sensor_data' in source:
        return True, "PASS: Correct QoS used"
    return False, "FAIL: Use qos_profile_sensor_data (not qos_profile_default) for LaserScan"

def test_callback_processes_data():
    with open('node.py', 'r') as f:
        source = f.read()
    callback_body = source.split('def scan_callback')[-1]
    if 'msg.ranges' in callback_body or ('ranges' in callback_body and 'msg' in callback_body):
        return True, "PASS: Callback processes msg.ranges"
    return False, "FAIL: scan_callback must process msg.ranges, not just 'pass'"

def test_sensor_qos_imported():
    with open('node.py', 'r') as f:
        source = f.read()
    if 'qos_profile_sensor_data' in source and 'from rclpy.qos import' in source:
        return True, "PASS: qos_profile_sensor_data imported from rclpy.qos"
    return False, "FAIL: Import qos_profile_sensor_data from rclpy.qos"

TESTS = [test_correct_qos, test_callback_processes_data, test_sensor_qos_imported]
""",
        "bugs": [
            "Wrong QoS: use qos_profile_sensor_data not qos_profile_default",
            "scan_callback body is empty (pass) — must process msg.ranges",
            "qos_profile_sensor_data not imported"
        ]
    },

    # ── 3. Twist wrong axes (2 bugs) ─────────────────────────────────────────
    {
        "id": 2,
        "description": "Velocity publisher: wrong linear and angular axes",
        "difficulty": "easy",
        "node_code": """\
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist


class VelPublisher(Node):
    def __init__(self):
        super().__init__('vel_publisher')
        self.publisher_ = self.create_publisher(Twist, '/cmd_vel', 10)
        self.timer = self.create_timer(0.5, self.send_velocity)

    def send_velocity(self):
        msg = Twist()
        msg.linear.z = 0.5
        msg.angular.x = 0.2
        self.publisher_.publish(msg)
        self.get_logger().info('Published velocity')


def main(args=None):
    rclpy.init(args=args)
    node = VelPublisher()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()
""",
        "test_code": """\
def test_linear_x():
    with open('node.py', 'r') as f:
        source = f.read()
    if 'msg.linear.x' in source:
        return True, "PASS: msg.linear.x set correctly"
    return False, "FAIL: Forward velocity must use msg.linear.x, not msg.linear.z"

def test_angular_z():
    with open('node.py', 'r') as f:
        source = f.read()
    if 'msg.angular.z' in source:
        return True, "PASS: msg.angular.z set correctly"
    return False, "FAIL: Rotation must use msg.angular.z, not msg.angular.x"

def test_cmd_vel_topic():
    with open('node.py', 'r') as f:
        source = f.read()
    if "'/cmd_vel'" in source or '"/cmd_vel"' in source:
        return True, "PASS: Correct /cmd_vel topic"
    return False, "FAIL: Topic should be /cmd_vel"

TESTS = [test_linear_x, test_angular_z, test_cmd_vel_topic]
""",
        "bugs": [
            "msg.linear.z should be msg.linear.x",
            "msg.angular.x should be msg.angular.z"
        ]
    },

    # ── 4. TF2 wrong frame + wrong quaternion (2 bugs) ────────────────────────
    {
        "id": 3,
        "description": "TF2 broadcaster: wrong child frame + non-normalised quaternion",
        "difficulty": "medium",
        "node_code": """\
import rclpy
from rclpy.node import Node
from tf2_ros import TransformBroadcaster
from geometry_msgs.msg import TransformStamped


class TFBroadcaster(Node):
    def __init__(self):
        super().__init__('tf_broadcaster')
        self.br = TransformBroadcaster(self)
        self.timer = self.create_timer(0.1, self.broadcast_transform)

    def broadcast_transform(self):
        t = TransformStamped()
        t.header.stamp = self.get_clock().now().to_msg()
        t.header.frame_id = 'world'
        t.child_frame_id = 'robot_base'
        t.transform.translation.x = 1.0
        t.transform.rotation.w = 0.0
        self.br.sendTransform(t)


def main(args=None):
    rclpy.init(args=args)
    node = TFBroadcaster()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()
""",
        "test_code": """\
def test_child_frame():
    with open('node.py', 'r') as f:
        source = f.read()
    if "child_frame_id = 'base_link'" in source or 'child_frame_id = "base_link"' in source:
        return True, "PASS: child_frame_id is 'base_link'"
    return False, "FAIL: child_frame_id must be 'base_link', not 'robot_base'"

def test_quaternion_normalized():
    with open('node.py', 'r') as f:
        source = f.read()
    if 'rotation.w = 1.0' in source:
        return True, "PASS: Quaternion w=1.0 (identity rotation)"
    return False, "FAIL: rotation.w must be 1.0 for identity (no rotation), not 0.0"

def test_world_frame():
    with open('node.py', 'r') as f:
        source = f.read()
    if "frame_id = 'world'" in source or 'frame_id = "world"' in source:
        return True, "PASS: Parent frame is 'world'"
    return False, "FAIL: header.frame_id should be 'world'"

TESTS = [test_child_frame, test_quaternion_normalized, test_world_frame]
""",
        "bugs": [
            "child_frame_id = 'robot_base' should be 'base_link'",
            "rotation.w = 0.0 is invalid — must be 1.0 for identity quaternion"
        ]
    },

    # ── 5. Parameter: undeclared + wrong type + wrong default (3 bugs) ────────
    {
        "id": 4,
        "description": "Parameter node: undeclared param, wrong type, wrong default value",
        "difficulty": "hard",
        "node_code": """\
import rclpy
from rclpy.node import Node


class ParamNode(Node):
    def __init__(self):
        super().__init__('param_node')
        speed = self.get_parameter('speed_limit').value
        self.get_logger().info(f'Speed: {speed}')
        self.declare_parameter('max_retries', 'three')
        self.declare_parameter('timeout_sec', -1.0)


def main(args=None):
    rclpy.init(args=args)
    node = ParamNode()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()
""",
        "test_code": """\
def test_declare_before_get():
    with open('node.py', 'r') as f:
        source = f.read()
    lines = source.split('\\n')
    declare = next((i for i, l in enumerate(lines) if 'declare_parameter' in l and 'speed_limit' in l), -1)
    get = next((i for i, l in enumerate(lines) if 'get_parameter' in l and 'speed_limit' in l), -1)
    if declare != -1 and get != -1 and declare < get:
        return True, "PASS: declare_parameter before get_parameter"
    return False, "FAIL: Call declare_parameter('speed_limit', 1.0) BEFORE get_parameter"

def test_max_retries_int():
    with open('node.py', 'r') as f:
        source = f.read()
    if "declare_parameter('max_retries', 3)" in source or 'declare_parameter("max_retries", 3)' in source:
        return True, "PASS: max_retries is integer 3"
    return False, "FAIL: max_retries must be integer 3, not string 'three'"

def test_timeout_positive():
    with open('node.py', 'r') as f:
        source = f.read()
    import re
    matches = re.findall(r"declare_parameter\(['\"]timeout_sec['\"],\s*([\d.]+)\)", source)
    if matches and float(matches[0]) > 0:
        return True, f"PASS: timeout_sec has positive default ({matches[0]})"
    return False, "FAIL: timeout_sec default must be a positive float (e.g. 5.0), not -1.0"

TESTS = [test_declare_before_get, test_max_retries_int, test_timeout_positive]
""",
        "bugs": [
            "get_parameter('speed_limit') called before declare_parameter",
            "max_retries declared as string 'three', must be int 3",
            "timeout_sec default is -1.0 (invalid), must be positive e.g. 5.0"
        ]
    },

    # ── 6. Action server wrong goal type + missing feedback (2 bugs) ──────────
    {
        "id": 5,
        "description": "Action server: wrong goal type check + missing feedback publish",
        "difficulty": "medium",
        "node_code": """\
import rclpy
from rclpy.node import Node
from rclpy.action import ActionServer
from example_interfaces.action import Fibonacci


class FibActionServer(Node):
    def __init__(self):
        super().__init__('fibonacci_action_server')
        self._action_server = ActionServer(
            self,
            Fibonacci,
            'fibonacci',
            self.execute_callback
        )

    def execute_callback(self, goal_handle):
        self.get_logger().info('Executing goal...')
        sequence = [0, 1]
        for i in range(1, goal_handle.request.order):
            sequence.append(sequence[i] + sequence[i-1])
        goal_handle.succeed()
        result = Fibonacci.Result()
        result.sequence = sequence
        return result


def main(args=None):
    rclpy.init(args=args)
    node = FibActionServer()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()
""",
        "test_code": """\
def test_feedback_published():
    with open('node.py', 'r') as f:
        source = f.read()
    if 'publish_feedback' in source:
        return True, "PASS: publish_feedback called during execution"
    return False, "FAIL: Must call goal_handle.publish_feedback(feedback_msg) in execute_callback"

def test_result_returned():
    with open('node.py', 'r') as f:
        source = f.read()
    if 'Fibonacci.Result()' in source and 'result.sequence' in source:
        return True, "PASS: Result object created and sequence set"
    return False, "FAIL: Create Fibonacci.Result() and set result.sequence before returning"

def test_goal_succeed_called():
    with open('node.py', 'r') as f:
        source = f.read()
    if 'goal_handle.succeed()' in source:
        return True, "PASS: goal_handle.succeed() called"
    return False, "FAIL: Must call goal_handle.succeed() before returning result"

TESTS = [test_feedback_published, test_result_returned, test_goal_succeed_called]
""",
        "bugs": [
            "execute_callback never calls goal_handle.publish_feedback()",
            "No feedback message created or published during sequence computation"
        ]
    },

    # ── 7. Service server wrong response field + missing return ───────────────
    {
        "id": 6,
        "description": "Service server: wrong response field name + missing return statement",
        "difficulty": "medium",
        "node_code": """\
import rclpy
from rclpy.node import Node
from example_interfaces.srv import AddTwoInts


class AddTwoIntsServer(Node):
    def __init__(self):
        super().__init__('add_two_ints_server')
        self.srv = self.create_service(
            AddTwoInts,
            'add_two_ints',
            self.add_callback
        )

    def add_callback(self, request, response):
        response.result = request.a + request.b
        self.get_logger().info(f'{request.a} + {request.b} = {response.result}')


def main(args=None):
    rclpy.init(args=args)
    node = AddTwoIntsServer()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()
""",
        "test_code": """\
def test_correct_response_field():
    with open('node.py', 'r') as f:
        source = f.read()
    if 'response.sum' in source:
        return True, "PASS: response.sum used correctly"
    return False, "FAIL: Use response.sum (not response.result) — AddTwoInts response field is 'sum'"

def test_return_response():
    with open('node.py', 'r') as f:
        source = f.read()
    callback = source.split('def add_callback')[-1]
    if 'return response' in callback:
        return True, "PASS: response returned from callback"
    return False, "FAIL: add_callback must return response at the end"

def test_logger_present():
    with open('node.py', 'r') as f:
        source = f.read()
    if 'get_logger' in source and 'info' in source:
        return True, "PASS: Logger info present"
    return False, "FAIL: Keep the get_logger().info() log message"

TESTS = [test_correct_response_field, test_return_response, test_logger_present]
""",
        "bugs": [
            "response.result should be response.sum (AddTwoInts uses 'sum' field)",
            "add_callback missing 'return response' at the end"
        ]
    },

    # ── 8. Lifecycle node wrong state transition + missing configure ──────────
    {
        "id": 7,
        "description": "Lifecycle node: wrong transition method + missing on_configure",
        "difficulty": "hard",
        "node_code": """\
import rclpy
from rclpy.lifecycle import LifecycleNode
from rclpy.lifecycle import TransitionCallbackReturn


class CameraLifecycleNode(LifecycleNode):
    def __init__(self):
        super().__init__('camera_node')

    def on_activate(self, state):
        self.get_logger().info('Activating camera')
        self.publisher_ = self.create_lifecycle_publisher(
            'sensor_msgs/msg/Image',
            '/camera/image_raw',
            10
        )
        return TransitionCallbackReturn.SUCCESS

    def on_deactivate(self, state):
        self.get_logger().info('Deactivating camera')
        return TransitionCallbackReturn.SUCCESS


def main(args=None):
    rclpy.init(args=args)
    node = CameraLifecycleNode()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()
""",
        "test_code": """\
def test_on_configure_exists():
    with open('node.py', 'r') as f:
        source = f.read()
    if 'def on_configure' in source:
        return True, "PASS: on_configure callback defined"
    return False, "FAIL: LifecycleNode requires on_configure(state) — publishers should be created there, not in on_activate"

def test_publisher_in_configure():
    with open('node.py', 'r') as f:
        source = f.read()
    if 'def on_configure' in source:
        configure_body = source.split('def on_configure')[-1].split('def ')[0]
        if 'create_lifecycle_publisher' in configure_body:
            return True, "PASS: Publisher created in on_configure"
        return False, "FAIL: Move create_lifecycle_publisher into on_configure, not on_activate"
    return False, "FAIL: on_configure not defined — add it first"

def test_correct_image_import():
    with open('node.py', 'r') as f:
        source = f.read()
    if 'from sensor_msgs.msg import Image' in source:
        return True, "PASS: Image imported from sensor_msgs.msg"
    return False, "FAIL: Import Image type: from sensor_msgs.msg import Image, and use Image not string 'sensor_msgs/msg/Image'"

TESTS = [test_on_configure_exists, test_publisher_in_configure, test_correct_image_import]
""",
        "bugs": [
            "on_configure() callback missing — publishers must be created there",
            "create_lifecycle_publisher uses string type instead of imported Image class",
            "Publisher created in on_activate instead of on_configure"
        ]
    },

    # ── 9. Timer wrong period + missing destroy ───────────────────────────────
    {
        "id": 8,
        "description": "Sensor timer node: wrong timer period unit + missing cleanup",
        "difficulty": "easy",
        "node_code": """\
import rclpy
from rclpy.node import Node
from std_msgs.msg import Float32


class TemperatureSensor(Node):
    def __init__(self):
        super().__init__('temperature_sensor')
        self.publisher_ = self.create_publisher(Float32, '/temperature', 10)
        self.timer = self.create_timer(1000, self.read_temperature)
        self.get_logger().info('Temperature sensor started')

    def read_temperature(self):
        msg = Float32()
        msg.data = 36.5
        self.publisher_.publish(msg)


def main(args=None):
    rclpy.init(args=args)
    node = TemperatureSensor()
    rclpy.spin(node)
    rclpy.shutdown()
""",
        "test_code": """\
def test_timer_period_seconds():
    with open('node.py', 'r') as f:
        source = f.read()
    import re
    matches = re.findall(r'create_timer\(([^,)]+)', source)
    for m in matches:
        try:
            val = float(m.strip())
            if 0 < val <= 10:
                return True, f"PASS: Timer period {val}s is reasonable"
        except:
            pass
    return False, "FAIL: create_timer period should be in SECONDS (e.g. 1.0), not milliseconds (1000 = 16 minutes!)"

def test_destroy_node_called():
    with open('node.py', 'r') as f:
        source = f.read()
    if 'node.destroy_node()' in source:
        return True, "PASS: destroy_node() called in main"
    return False, "FAIL: Call node.destroy_node() before rclpy.shutdown() in main()"

def test_correct_topic():
    with open('node.py', 'r') as f:
        source = f.read()
    if "'/temperature'" in source or '"/temperature"' in source:
        return True, "PASS: /temperature topic correct"
    return False, "FAIL: Topic should be '/temperature'"

TESTS = [test_timer_period_seconds, test_destroy_node_called, test_correct_topic]
""",
        "bugs": [
            "create_timer(1000, ...) — 1000 means 1000 seconds! Should be 1.0 (seconds)",
            "main() missing node.destroy_node() before rclpy.shutdown()"
        ]
    },

    # ── 10. Multi-node composition wrong executor + missing spin ──────────────
    {
        "id": 9,
        "description": "Multi-node executor: wrong executor type + nodes not added",
        "difficulty": "hard",
        "node_code": """\
import rclpy
from rclpy.node import Node
from rclpy.executors import SingleThreadedExecutor
from std_msgs.msg import String


class TalkerNode(Node):
    def __init__(self):
        super().__init__('talker')
        self.pub = self.create_publisher(String, '/chatter', 10)
        self.timer = self.create_timer(1.0, self.talk)

    def talk(self):
        msg = String()
        msg.data = 'Hello ROS2'
        self.pub.publish(msg)


class ListenerNode(Node):
    def __init__(self):
        super().__init__('listener')
        self.sub = self.create_subscription(String, '/chatter', self.callback, 10)

    def callback(self, msg):
        self.get_logger().info(f'Heard: {msg.data}')


def main(args=None):
    rclpy.init(args=args)
    talker = TalkerNode()
    listener = ListenerNode()
    executor = SingleThreadedExecutor()
    executor.spin()
    rclpy.shutdown()
""",
        "test_code": """\
def test_multithreaded_executor():
    with open('node.py', 'r') as f:
        source = f.read()
    if 'MultiThreadedExecutor' in source:
        return True, "PASS: MultiThreadedExecutor used for multi-node composition"
    return False, "FAIL: Use MultiThreadedExecutor (not SingleThreadedExecutor) for running multiple nodes"

def test_nodes_added_to_executor():
    with open('node.py', 'r') as f:
        source = f.read()
    if 'executor.add_node' in source:
        return True, "PASS: Nodes added to executor with add_node()"
    return False, "FAIL: Add both nodes: executor.add_node(talker) and executor.add_node(listener)"

def test_executor_spin():
    with open('node.py', 'r') as f:
        source = f.read()
    if 'executor.spin()' in source:
        return True, "PASS: executor.spin() called"
    return False, "FAIL: Call executor.spin() to run all nodes"

TESTS = [test_multithreaded_executor, test_nodes_added_to_executor, test_executor_spin]
""",
        "bugs": [
            "SingleThreadedExecutor used — should be MultiThreadedExecutor for multi-node",
            "executor.add_node(talker) and executor.add_node(listener) never called"
        ]
    },
]
