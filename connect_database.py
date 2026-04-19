import mysql.connector

class MasterDeviceDB:

    def __init__(self):
        self.host = "localhost"
        self.user = "root"
        self.password = "11223344"
        self.database = "iot"
        self.conn = None
        self.cursor = None

    def connect(self):
        self.conn = mysql.connector.connect(
            host=self.host,
            user=self.user,
            password=self.password,
            database=self.database
        )
        self.cursor = self.conn.cursor(dictionary=True)

    def get_all(self):
        self.connect()
        sql = """
            SELECT id, device_number, distrik, ip_address, 
                   unit_number, source_power
            FROM master_device
            ORDER BY id ASC
        """
        self.cursor.execute(sql)
        result = self.cursor.fetchall()
        self.conn.close()
        return result

    def insert(self, device, distrik, ip, unit, power):
        self.connect()
        sql = """
            INSERT INTO master_device
            (device_number, distrik, ip_address, unit_number, source_power)
            VALUES (%s, %s, %s, %s, %s)
        """
        self.cursor.execute(sql, (device, distrik, ip, unit, power))
        self.conn.commit()
        self.conn.close()

    def delete_by_device_number(self, device_number):
        self.connect()
        sql = "DELETE FROM master_device WHERE device_number = %s"
        self.cursor.execute(sql, (device_number,))
        self.conn.commit()
        self.conn.close()

    def search(self, keyword):
        self.connect()
        sql = """
            SELECT id, device_number, distrik, ip_address, 
                   unit_number, source_power
            FROM master_device
            WHERE device_number LIKE %s
               OR distrik LIKE %s
               OR ip_address LIKE %s
               OR unit_number LIKE %s
               OR source_power LIKE %s
        """
        pattern = f"%{keyword}%"
        self.cursor.execute(sql, (pattern, pattern, pattern, pattern, pattern))
        result = self.cursor.fetchall()
        self.conn.close()
        return result

    def advanced_search(self, global_kw, device, distrik, ip, unit, power):
        self.connect()
        sql = """
            SELECT id, device_number, distrik, ip_address, 
                   unit_number, source_power
            FROM master_device
            WHERE 1=1
        """
        params = []
        
        if global_kw:
            sql += """ AND (device_number LIKE %s
               OR distrik LIKE %s
               OR ip_address LIKE %s
               OR unit_number LIKE %s
               OR source_power LIKE %s)"""
            pattern = f"%{global_kw}%"
            params.extend([pattern]*5)
            
        if device:
            sql += " AND device_number LIKE %s"
            params.append(f"%{device}%")
        if distrik:
            sql += " AND distrik LIKE %s"
            params.append(f"%{distrik}%")
        if ip:
            sql += " AND ip_address LIKE %s"
            params.append(f"%{ip}%")
        if unit:
            sql += " AND unit_number LIKE %s"
            params.append(f"%{unit}%")
        if power:
            sql += " AND source_power LIKE %s"
            params.append(f"%{power}%")

        sql += " ORDER BY id DESC"
        
        self.cursor.execute(sql, tuple(params))
        result = self.cursor.fetchall()
        self.conn.close()
        return result

class StatusDeviceDB:

    def __init__(self):
        # Config 1: MariaDB_BRCB
        self.config_brcb = {
            "host": "10.2.189.166",
            "user": "rnd_user",
            "password": "rnd_1234",
            "database": "db_smartd_ops",
            "connection_timeout": 3
        }
        # Config 2: MariaDB_BRCG
        self.config_brcg = {
            "host": "10.2.187.215",
            "user": "rnd_user",
            "password": "rnd_1234",
            "database": "db_smartd_ops",
            "connection_timeout": 3
        }

    def _execute_query_on_db(self, config, sql, params=None):
        """Helper to execute query on a specific database and return results."""
        conn = None
        cursor = None
        try:
            conn = mysql.connector.connect(**config)
            cursor = conn.cursor(dictionary=True)
            if params:
                cursor.execute(sql, tuple(params))
            else:
                cursor.execute(sql)
            return cursor.fetchall()
        except Exception as e:
            print(f"Error querying DB {config['host']}: {e}")
            return []
        finally:
            if cursor:
                cursor.close()
            if conn:
                conn.close()

    def get_all(self):
        sql = """
            SELECT 
                unitno,
                deviceid,
                deviceip,
                lastconnection,
                online_status,
                lastlat,
                lastlon,
                lastspeed,
                rpm,
                frontcamstatus,
                cabincamstatus,
                lasthm,
                freespacestatus
            FROM vw_status_device_unified
        """
        
        # Execute query on both databases
        results_brcb = self._execute_query_on_db(self.config_brcb, sql)
        results_brcg = self._execute_query_on_db(self.config_brcg, sql)
        
        # Combine results
        return results_brcb + results_brcg

    def get_dashboard_data(self):
        """Ambil data unit yang bermasalah (Kamera mati atau GPS minus) HANYA untuk unit ONLINE."""
        sql = """
            SELECT 
                unitno,
                deviceid,
                deviceip,
                lastconnection,
                online_status,
                lastlat,
                lastlon,
                lastspeed,
                frontcamstatus,
                cabincamstatus,
                lasthm
            FROM vw_status_device_unified
            WHERE online_status = 'ONLINE'
            AND (
                cabincamstatus IN ('false', '0') OR 
                frontcamstatus IN ('false', '0') OR 
                lastlat IN ('-8888', '-8887', '-8888.0', '-8887.0') OR 
                lastlon IN ('-8888', '-8887', '-8888.0', '-8887.0')
            )
        """
        
        results_brcb = self._execute_query_on_db(self.config_brcb, sql)
        results_brcg = self._execute_query_on_db(self.config_brcg, sql)
        
        # Pisahkan menjadi Camera Errors dan GPS errors
        def categorize(results):
            cam_errors = []
            gps_errors = []
            for row in results:
                # Cek camera
                cab = str(row.get('cabincamstatus', '')).lower()
                front = str(row.get('frontcamstatus', '')).lower()
                lat = str(row.get('lastlat', ''))
                lon = str(row.get('lastlon', ''))
                
                if cab in ('false', '0') or front in ('false', '0'):
                    cam_errors.append(row)
                if lat in ('-8888', '-8887', '-8888.0', '-8887.0') or lon in ('-8888', '-8887', '-8888.0', '-8887.0'):
                    gps_errors.append(row)
            return {"cam": cam_errors, "gps": gps_errors}
            
        return {
            "BRCB": categorize(results_brcb),
            "BRCG": categorize(results_brcg)
        }

    def advanced_search(self, global_kw, unitno, deviceid, deviceip, lastconnection,
                        online_status, lastlat, lastlon, lastspeed, rpm,
                        frontcamstatus, cabincamstatus, lasthm, freespacestatus):
        
        sql = """
            SELECT 
                unitno, deviceid, deviceip, lastconnection, online_status, 
                lastlat, lastlon, lastspeed, rpm, frontcamstatus, 
                cabincamstatus, lasthm, freespacestatus
            FROM vw_status_device_unified
            WHERE 1=1
        """
        
        params = []

        if global_kw:
            # We explicitly cast non-string types or rely on implicit casting. 
            sql += """ AND (
                unitno LIKE %s OR 
                deviceid LIKE %s OR 
                deviceip LIKE %s OR 
                lastconnection LIKE %s OR 
                online_status LIKE %s OR 
                lastlat LIKE %s OR 
                lastlon LIKE %s OR 
                lastspeed LIKE %s OR 
                rpm LIKE %s OR 
                frontcamstatus LIKE %s OR 
                cabincamstatus LIKE %s OR 
                lasthm LIKE %s OR 
                freespacestatus LIKE %s
            )"""
            pattern = f"%{global_kw}%"
            params.extend([pattern] * 13)
            
        # Individual field filters
        filters = [
            ("unitno", unitno),
            ("deviceid", deviceid),
            ("deviceip", deviceip),
            ("lastconnection", lastconnection),
            ("online_status", online_status),
            ("lastlat", lastlat),
            ("lastlon", lastlon),
            ("lastspeed", lastspeed),
            ("rpm", rpm),
            ("frontcamstatus", frontcamstatus),
            ("cabincamstatus", cabincamstatus),
            ("lasthm", lasthm),
            ("freespacestatus", freespacestatus)
        ]
        
        for col, val in filters:
            if val:
                sql += f" AND {col} LIKE %s"
                params.append(f"%{val}%")

        # Execute query with filters on both databases
        results_brcb = self._execute_query_on_db(self.config_brcb, sql, params)
        results_brcg = self._execute_query_on_db(self.config_brcg, sql, params)
        
        # Combine results
        return results_brcb + results_brcg