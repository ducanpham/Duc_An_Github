import carla
import pygame
import matplotlib.pyplot as plt
import numpy as np
import math
import time
from matplotlib.backends.backend_agg import FigureCanvasAgg
import weakref

class ADAS_Orchestrator:
    def __init__(self, world, client):
        self.world = world
        self.client = client
        self.blueprint_library = self.world.get_blueprint_library()
        self.actor_list = []
    
    def clear_scenario(self):
        print("Clearing scenario...")
        for actor in self.actor_list:
            if actor is not None:
                if actor.type_id.startswith('sensor.'):
                    actor.stop()
                if actor.is_alive:
                    actor.destroy()
        self.actor_list.clear()

    def setup_scenario(self, exp_id, spawn_point):
        """
        Sets up specific NPCs, pedestrians, or traffic cones based on the experiment ID.
        Returns the spawned ego_vehicle.
        """
        self.clear_scenario()
        
        # Spawn ego vehicle
        ego_bp = self.blueprint_library.find('vehicle.tesla.model3')
        ego_bp.set_attribute('role_name', 'ego')
        ego_vehicle = self.world.try_spawn_actor(ego_bp, spawn_point)
        
        if ego_vehicle is None:
            print("Failed to spawn ego vehicle!")
            return None
            
        self.actor_list.append(ego_vehicle)

        # Set up specific scenario elements based on exp_id
        if exp_id == 1: # AEB - spawn a stationary vehicle ahead
            npc_bp = self.blueprint_library.filter('vehicle.*')[0]
            spawn_fwd = spawn_point.location + spawn_point.get_forward_vector() * 30
            spawn_transform = carla.Transform(spawn_fwd, spawn_point.rotation)
            npc = self.world.try_spawn_actor(npc_bp, spawn_transform)
            if npc:
                self.actor_list.append(npc)
        elif exp_id == 2: # ACC - spawn a moving vehicle ahead
            npc_bp = self.blueprint_library.filter('vehicle.*')[0]
            spawn_fwd = spawn_point.location + spawn_point.get_forward_vector() * 40
            spawn_transform = carla.Transform(spawn_fwd, spawn_point.rotation)
            npc = self.world.try_spawn_actor(npc_bp, spawn_transform)
            if npc:
                npc.set_autopilot(True)
                self.actor_list.append(npc)
        elif exp_id == 4: # Auto Parking
            # Boilerplate to spawn parked cars
            pass
        elif exp_id == 26: # High-Speed Cross Traffic
            # Boilerplate to spawn crossing car
            pass

        return ego_vehicle


class ADAS_Ultimate_Lab:
    def __init__(self):
        pygame.init()
        self.display = pygame.display.set_mode((1280, 720))
        pygame.display.set_caption("ADAS Ultimate Lab")
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("Arial", 20)
        
        self.client = carla.Client('localhost', 2000)
        self.client.set_timeout(10.0)
        self.world = self.client.get_world()
        
        self.orchestrator = ADAS_Orchestrator(self.world, self.client)
        
        self.state = "MENU" # MENU -> SIMULATING -> ANALYSIS
        self.exp_id = 0
        
        self.ego_vehicle = None
        self.camera_rgb = None
        self.image_surface = None
        
        self.acc_prev_err = 0.0 # PID Memory stored in class level
        self.acc_integral = 0.0
        
        # Data for analysis
        self.analysis_data = []
        self.latest_sensor_data = {}
        
        self.reset_scenario()
        
    def reset_scenario(self):
        spawn_points = self.world.get_map().get_spawn_points()
        spawn_point = spawn_points[0] if spawn_points else carla.Transform()
        
        self.ego_vehicle = self.orchestrator.setup_scenario(self.exp_id, spawn_point)
        self.latest_sensor_data.clear()
        self.acc_prev_err = 0.0
        self.acc_integral = 0.0
        
        if self.ego_vehicle is not None:
            # Always spawn RGB camera for main display
            bp_lib = self.world.get_blueprint_library()
            cam_bp = bp_lib.find('sensor.camera.rgb')
            cam_bp.set_attribute('image_size_x', '1280')
            cam_bp.set_attribute('image_size_y', '720')
            cam_bp.set_attribute('fov', '90')
            cam_transform = carla.Transform(carla.Location(x=0.8, z=1.7))
            self.camera_rgb = self.world.spawn_actor(cam_bp, cam_transform, attach_to=self.ego_vehicle)
            self.orchestrator.actor_list.append(self.camera_rgb)
            
            weak_self = weakref.ref(self)
            self.camera_rgb.listen(lambda image: ADAS_Ultimate_Lab._parse_image(weak_self, image))
            
            # Attach experiment-specific sensors
            self._attach_experiment_sensors()

    def _attach_experiment_sensors(self):
        bp_lib = self.world.get_blueprint_library()
        
        if self.exp_id == 22: # Lane Departure Warning (LDW)
            ldw_bp = bp_lib.find('sensor.other.lane_invasion')
            ldw_sensor = self.world.spawn_actor(ldw_bp, carla.Transform(), attach_to=self.ego_vehicle)
            self.orchestrator.actor_list.append(ldw_sensor)
            ldw_sensor.listen(lambda data: self.sensor_callback(data, 'lane_invasion'))
            
        elif self.exp_id == 23: # Event Data Recorder (EDR)
            col_bp = bp_lib.find('sensor.other.collision')
            col_sensor = self.world.spawn_actor(col_bp, carla.Transform(), attach_to=self.ego_vehicle)
            self.orchestrator.actor_list.append(col_sensor)
            col_sensor.listen(lambda data: self.sensor_callback(data, 'collision'))
            
            imu_bp = bp_lib.find('sensor.other.imu')
            imu_sensor = self.world.spawn_actor(imu_bp, carla.Transform(), attach_to=self.ego_vehicle)
            self.orchestrator.actor_list.append(imu_sensor)
            imu_sensor.listen(lambda data: self.sensor_callback(data, 'imu'))
            
        elif self.exp_id == 24: # Monocular Depth AEB
            depth_bp = bp_lib.find('sensor.camera.depth')
            depth_sensor = self.world.spawn_actor(depth_bp, carla.Transform(carla.Location(x=0.8, z=1.7)), attach_to=self.ego_vehicle)
            self.orchestrator.actor_list.append(depth_sensor)
            depth_sensor.listen(lambda data: self.sensor_callback(data, 'depth'))
            
        elif self.exp_id == 25: # Drivable Free-Space Detection
            seg_bp = bp_lib.find('sensor.camera.semantic_segmentation')
            seg_sensor = self.world.spawn_actor(seg_bp, carla.Transform(carla.Location(x=0.8, z=1.7)), attach_to=self.ego_vehicle)
            self.orchestrator.actor_list.append(seg_sensor)
            seg_sensor.listen(lambda data: self.sensor_callback(data, 'semantic_segmentation'))
            
        elif self.exp_id == 26: # High-Speed Cross Traffic Alert (FCW)
            dvs_bp = bp_lib.find('sensor.camera.dvs')
            dvs_sensor = self.world.spawn_actor(dvs_bp, carla.Transform(carla.Location(x=0.8, z=1.7)), attach_to=self.ego_vehicle)
            self.orchestrator.actor_list.append(dvs_sensor)
            dvs_sensor.listen(lambda data: self.sensor_callback(data, 'dvs'))
            
        elif self.exp_id == 27: # Optical Flow Time-To-Collision
            opt_bp = bp_lib.find('sensor.camera.optical_flow')
            opt_sensor = self.world.spawn_actor(opt_bp, carla.Transform(carla.Location(x=0.8, z=1.7)), attach_to=self.ego_vehicle)
            self.orchestrator.actor_list.append(opt_sensor)
            opt_sensor.listen(lambda data: self.sensor_callback(data, 'optical_flow'))
            
        elif self.exp_id == 28: # 3D Point Cloud Clustering
            lidar_bp = bp_lib.find('sensor.lidar.ray_cast')
            lidar_sensor = self.world.spawn_actor(lidar_bp, carla.Transform(carla.Location(z=2.0)), attach_to=self.ego_vehicle)
            self.orchestrator.actor_list.append(lidar_sensor)
            lidar_sensor.listen(lambda data: self.sensor_callback(data, 'lidar'))
            
        elif self.exp_id == 29: # Semantic Lidar Obstacle Filtering
            sem_lidar_bp = bp_lib.find('sensor.lidar.ray_cast_semantic')
            sem_lidar_sensor = self.world.spawn_actor(sem_lidar_bp, carla.Transform(carla.Location(z=2.0)), attach_to=self.ego_vehicle)
            self.orchestrator.actor_list.append(sem_lidar_sensor)
            sem_lidar_sensor.listen(lambda data: self.sensor_callback(data, 'semantic_lidar'))
            
        elif self.exp_id == 30: # Radar Doppler Velocity
            radar_bp = bp_lib.find('sensor.other.radar')
            radar_sensor = self.world.spawn_actor(radar_bp, carla.Transform(carla.Location(x=2.0, z=1.0)), attach_to=self.ego_vehicle)
            self.orchestrator.actor_list.append(radar_sensor)
            radar_sensor.listen(lambda data: self.sensor_callback(data, 'radar'))

    def sensor_callback(self, data, sensor_type):
        # Callback wrapper to safely inject sensor data into the main loop
        self.latest_sensor_data[sensor_type] = data

    @staticmethod
    def _parse_image(weak_self, image):
        self = weak_self()
        if not self:
            return
        array = np.frombuffer(image.raw_data, dtype=np.dtype("uint8"))
        array = np.reshape(array, (image.height, image.width, 4))
        array = array[:, :, :3]
        array = array[:, :, ::-1]
        surface = pygame.surfarray.make_surface(array.swapaxes(0, 1))
        self.image_surface = surface

    def get_vehicle_speed(self):
        if self.ego_vehicle is not None and self.ego_vehicle.is_alive:
            vel = self.ego_vehicle.get_velocity()
            return 3.6 * math.sqrt(vel.x**2 + vel.y**2 + vel.z**2) # km/h
        return 0.0
        
    def get_distance_to_lead_vehicle(self):
        if self.ego_vehicle is not None and self.ego_vehicle.is_alive:
            ego_loc = self.ego_vehicle.get_location()
            min_dist = float('inf')
            for actor in self.world.get_actors().filter('vehicle.*'):
                if actor.id != self.ego_vehicle.id:
                    loc = actor.get_location()
                    dist = ego_loc.distance(loc)
                    if dist < min_dist:
                        min_dist = dist
            return min_dist
        return float('inf')

    def run_menu(self):
        self.display.fill((30, 30, 30))
        title = self.font.render("ADAS Ultimate Lab - Select Experiment", True, (255, 255, 255))
        self.display.blit(title, (50, 20))
        
        experiments = [
            (0, "0: Manual Control"),
            (1, "1: AEB (Automatic Emergency Braking)"),
            (2, "2: ACC (Adaptive Cruise Control) via PID"),
            (3, "3: LKA (Lane Keeping Assist)"),
            (4, "4: Auto Parking via FSM"),
            (22, "Q: Lane Departure Warning (LDW)"),
            (23, "W: Event Data Recorder (EDR / Blackbox)"),
            (24, "E: Monocular Depth AEB"),
            (25, "R: Drivable Free-Space Detection"),
            (26, "T: High-Speed Cross Traffic Alert (FCW)"),
            (27, "Y: Optical Flow Time-To-Collision"),
            (28, "U: 3D Point Cloud Clustering"),
            (29, "I: Semantic Lidar Obstacle Filtering"),
            (30, "O: Radar Doppler Velocity (Blind Spot)")
        ]
        
        y_offset = 60
        for exp_id, name in experiments:
            text = self.font.render(name, True, (200, 200, 200))
            self.display.blit(text, (50, y_offset))
            y_offset += 30
            
        pygame.display.flip()
        
        key_mapping = {
            pygame.K_0: 0, pygame.K_1: 1, pygame.K_2: 2, pygame.K_3: 3, pygame.K_4: 4,
            pygame.K_q: 22, pygame.K_w: 23, pygame.K_e: 24, pygame.K_r: 25, pygame.K_t: 26,
            pygame.K_y: 27, pygame.K_u: 28, pygame.K_i: 29, pygame.K_o: 30
        }
        
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN:
                if event.key in key_mapping:
                    self.exp_id = key_mapping[event.key]
                    self.reset_scenario()
                    self.state = "SIMULATING"
        return True

    def _get_hardware_control(self):
        # Logitech G29 Fallback to Keyboard
        control = carla.VehicleControl()
        keys = pygame.key.get_pressed()
        if keys[pygame.K_w] or keys[pygame.K_UP]:
            control.throttle = 1.0
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:
            control.brake = 1.0
        if keys[pygame.K_a] or keys[pygame.K_LEFT]:
            control.steer = -1.0
        if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
            control.steer = 1.0
        control.hand_brake = keys[pygame.K_SPACE]
        return control

    def _render_analysis_chart(self):
        """ Render a matplotlib chart directly into a Pygame surface """
        fig, ax = plt.subplots(figsize=(6, 4), dpi=100)
        
        # Example plot: Speed over time
        if len(self.analysis_data) > 0:
            times = [d[0] for d in self.analysis_data]
            speeds = [d[1] for d in self.analysis_data]
            ax.plot(times, speeds, label='Ego Speed (km/h)')
            
        ax.set_title("Post-Simulation Analysis")
        ax.set_xlabel("Time (s)")
        ax.set_ylabel("Speed (km/h)")
        ax.legend()
        ax.grid(True)
        
        canvas = FigureCanvasAgg(fig)
        canvas.draw()
        renderer = canvas.get_renderer()
        raw_data = renderer.tostring_rgb()
        size = canvas.get_width_height()
        
        surf = pygame.image.fromstring(raw_data, size, "RGB")
        plt.close(fig)
        return surf

    def run_simulation(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.state = "MENU"
                    self.orchestrator.clear_scenario()
                    return True
                elif event.key == pygame.K_RETURN: # Enter ANALYSIS mode
                    self.state = "ANALYSIS"
                    return True
                
        if self.image_surface is not None:
            self.display.blit(self.image_surface, (0, 0))
            
        control = self._get_hardware_control()
        
        if self.ego_vehicle is not None and self.ego_vehicle.is_alive:
            speed = self.get_vehicle_speed()
            dist = self.get_distance_to_lead_vehicle()
            current_time = time.time()
            
            # ADAS Logic Switch
            if self.exp_id == 0:
                # Manual Control
                pass
                
            elif self.exp_id == 1:
                # AEB Logic
                ttc = dist / (max(speed / 3.6, 0.001))
                if ttc < 2.0 and dist < 50:
                    control.brake = 1.0
                    control.throttle = 0.0
                    text = self.font.render("AEB ENGAGED!", True, (255, 0, 0))
                    self.display.blit(text, (500, 100))
                    
            elif self.exp_id == 2:
                # ACC Logic via PID
                target_speed = 50.0 # km/h
                target_dist = 20.0
                
                # Simple P-control for distance
                if dist < 50:
                    target_speed = min(target_speed, max(0, (dist - target_dist) * 2.0))
                
                err = target_speed - speed
                self.acc_integral += err * 0.05
                deriv = (err - self.acc_prev_err) / 0.05
                self.acc_prev_err = err
                
                throttle_cmd = 0.05 * err + 0.01 * self.acc_integral + 0.01 * deriv
                
                if throttle_cmd > 0:
                    control.throttle = min(1.0, throttle_cmd)
                    control.brake = 0.0
                else:
                    control.throttle = 0.0
                    control.brake = min(1.0, -throttle_cmd)
                    
            elif self.exp_id == 3:
                # LKA Logic
                # Student to implement using waypoint/lane extraction
                pass
                
            elif self.exp_id == 4:
                # Auto Parking
                # Student to implement state machine for parking maneuvers
                pass
                
            elif self.exp_id == 22:
                # Lane Departure Warning (LDW)
                if 'lane_invasion' in self.latest_sensor_data:
                    invasion_event = self.latest_sensor_data['lane_invasion']
                    text = self.font.render("LANE DEPARTURE WARNING!", True, (255, 165, 0))
                    self.display.blit(text, (500, 150))
                    # Optional: clear the event so it doesn't stay forever, or let it timeout
                    
            elif self.exp_id == 23:
                # Event Data Recorder (EDR / Blackbox)
                if 'collision' in self.latest_sensor_data:
                    collision_event = self.latest_sensor_data['collision']
                    impulse = collision_event.normal_impulse
                    intensity = math.sqrt(impulse.x**2 + impulse.y**2 + impulse.z**2)
                    text = self.font.render(f"CRASH! Intensity: {intensity:.0f}", True, (255, 0, 0))
                    self.display.blit(text, (500, 150))
                if 'imu' in self.latest_sensor_data:
                    imu_data = self.latest_sensor_data['imu']
                    # Log IMU data
                    pass
                    
            elif self.exp_id == 24:
                # Monocular Depth AEB
                if 'depth' in self.latest_sensor_data:
                    depth_image = self.latest_sensor_data['depth']
                    # Student to process depth_image to estimate distance
                    pass
                    
            elif self.exp_id == 25:
                # Drivable Free-Space Detection
                if 'semantic_segmentation' in self.latest_sensor_data:
                    seg_image = self.latest_sensor_data['semantic_segmentation']
                    # Student to process tag 7 (road mask)
                    pass
                    
            elif self.exp_id == 26:
                # High-Speed Cross Traffic Alert (FCW)
                if 'dvs' in self.latest_sensor_data:
                    dvs_events = self.latest_sensor_data['dvs']
                    # Student to process event camera spikes
                    pass
                    
            elif self.exp_id == 27:
                # Optical Flow Time-To-Collision
                if 'optical_flow' in self.latest_sensor_data:
                    opt_image = self.latest_sensor_data['optical_flow']
                    # Student to process flow vectors
                    pass
                    
            elif self.exp_id == 28:
                # 3D Point Cloud Clustering
                if 'lidar' in self.latest_sensor_data:
                    lidar_data = self.latest_sensor_data['lidar']
                    # Student to parse raw point cloud data
                    pass
                    
            elif self.exp_id == 29:
                # Semantic Lidar Obstacle Filtering
                if 'semantic_lidar' in self.latest_sensor_data:
                    sem_lidar_data = self.latest_sensor_data['semantic_lidar']
                    # Student to filter out vegetation and ground points natively
                    pass
                    
            elif self.exp_id == 30:
                # Radar Doppler Velocity (Blind Spot)
                if 'radar' in self.latest_sensor_data:
                    radar_data = self.latest_sensor_data['radar']
                    # Student to parse radar data (velocity, azimuth, altitude, depth)
                    pass
                
            self.ego_vehicle.apply_control(control)
            
            # Record data for analysis
            self.analysis_data.append((current_time, speed))
            
            # HUD
            hud_speed = self.font.render(f"Speed: {speed:.1f} km/h", True, (0, 255, 0))
            self.display.blit(hud_speed, (20, 20))
            hud_exp = self.font.render(f"Experiment ID: {self.exp_id}", True, (0, 255, 255))
            self.display.blit(hud_exp, (20, 50))
            hud_hint = self.font.render("Press ENTER for Analysis, ESC for Menu", True, (255, 255, 255))
            self.display.blit(hud_hint, (20, 80))
            
        pygame.display.flip()
        self.clock.tick(30)
        return True

    def run_analysis(self):
        self.display.fill((50, 50, 50))
        
        # Render the matplotlib chart to a surface
        chart_surface = self._render_analysis_chart()
        self.display.blit(chart_surface, (340, 160)) # Center-ish
        
        text = self.font.render("ANALYSIS MODE - Press ESC to return to Menu", True, (255, 255, 255))
        self.display.blit(text, (400, 50))
        
        pygame.display.flip()
        
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.state = "MENU"
                    self.analysis_data.clear() # Clear data for next run
                    self.orchestrator.clear_scenario()
                    
        self.clock.tick(30)
        return True

    def run(self):
        running = True
        while running:
            if self.state == "MENU":
                running = self.run_menu()
            elif self.state == "SIMULATING":
                running = self.run_simulation()
            elif self.state == "ANALYSIS":
                running = self.run_analysis()
                
        self.orchestrator.clear_scenario()
        pygame.quit()

if __name__ == '__main__':
    try:
        app = ADAS_Ultimate_Lab()
        app.run()
    except Exception as e:
        print(f"Error: {e}")
