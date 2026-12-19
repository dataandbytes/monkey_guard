/**
 * MonkeyGuard — Arduino actuator controller
 * ==========================================
 * Listens for serial commands from Raspberry Pi:
 *   T<pin_angle>,<tilt_angle>  → aim servos
 *   F                           → fire water cannon (pump ON + valve OPEN)
 *   S                           → stop water (pump OFF + valve CLOSED)
 *   H                           → home (return servos to rest position)
 *   A                           → play alarm tone
 *
 * Wiring (adjust pins to your setup):
 *   Servo pan  (horizontal) → pin 9
 *   Servo tilt (vertical)   → pin 10
 *   Pump relay              → pin 6
 *   Solenoid valve relay    → pin 7
 *   Buzzer / alarm speaker  → pin 8
 *   Status LED              → pin 13 (built-in)
 */

#include <Servo.h>

// ------------------------------------------------------------------  Pins
const int PIN_SERVO_PAN  = 9;
const int PIN_SERVO_TILT = 10;
const int PIN_PUMP_RELAY    = 6;
const int PIN_VALVE_RELAY   = 7;
const int PIN_ALARM         = 8;
const int PIN_STATUS_LED    = LED_BUILTIN;

// ------------------------------------------------------------------  Servos
Servo servoPan;
Servo servoTilt;

// ------------------------------------------------------------------  Defaults
int homePan  = 90;
int homeTilt = 90;

int currentPan  = 90;
int currentTilt = 90;

// ------------------------------------------------------------------  Serial buffer
const int BUF_SIZE = 32;
char buffer[BUF_SIZE];
int bufPos = 0;

// ------------------------------------------------------------------  Setup
void setup() {
    Serial.begin(115200);
    while (!Serial) { delay(10); }

    pinMode(PIN_PUMP_RELAY,  OUTPUT);
    pinMode(PIN_VALVE_RELAY, OUTPUT);
    pinMode(PIN_ALARM,       OUTPUT);
    pinMode(PIN_STATUS_LED,  OUTPUT);

    digitalWrite(PIN_PUMP_RELAY,  LOW);   // off
    digitalWrite(PIN_VALVE_RELAY, LOW);   // off
    digitalWrite(PIN_ALARM,       LOW);
    digitalWrite(PIN_STATUS_LED,  LOW);

    servoPan.attach(PIN_SERVO_PAN);
    servoTilt.attach(PIN_SERVO_TILT);

    goHome();

    Serial.println("OK");  // signal ready
}

// ------------------------------------------------------------------  Main loop
void loop() {
    while (Serial.available() > 0) {
        char c = Serial.read();
        if (c == '\n' || c == '\r') {
            if (bufPos > 0) {
                buffer[bufPos] = '\0';
                dispatch(buffer);
                bufPos = 0;
            }
        } else if (bufPos < BUF_SIZE - 1) {
            buffer[bufPos++] = c;
        }
    }
}

// ------------------------------------------------------------------  Command dispatch
void dispatch(const char* cmd) {
    digitalWrite(PIN_STATUS_LED, HIGH);

    switch (cmd[0]) {
        case 'T':
        case 't':
            parseTarget(cmd + 1);
            break;
        case 'F':
        case 'f':
            fireOn();
            break;
        case 'S':
        case 's':
            fireOff();
            break;
        case 'H':
        case 'h':
            goHome();
            break;
        case 'A':
        case 'a':
            playAlarm();
            break;
    }

    digitalWrite(PIN_STATUS_LED, LOW);
}

// ------------------------------------------------------------------  Aim
void parseTarget(const char* s) {
    int pan = homePan;
    int tilt = homeTilt;

    // Scan for comma separator
    const char* comma = strchr(s, ',');
    if (comma != NULL) {
        pan = constrain(atoi(s), 0, 180);
        tilt = constrain(atoi(comma + 1), 0, 180);
    } else {
        pan = constrain(atoi(s), 0, 180);
    }

    currentPan  = pan;
    currentTilt = tilt;

    servoPan.write(currentPan);
    servoTilt.write(currentTilt);
}

// ------------------------------------------------------------------  Fire
void fireOn() {
    // Pump needs a moment to build pressure before opening valve
    digitalWrite(PIN_PUMP_RELAY, HIGH);
    delay(300);
    digitalWrite(PIN_VALVE_RELAY, HIGH);
    Serial.println("WATER_ON");
}

void fireOff() {
    // Close valve first, then kill pump
    digitalWrite(PIN_VALVE_RELAY, LOW);
    delay(200);
    digitalWrite(PIN_PUMP_RELAY, LOW);
    Serial.println("WATER_OFF");
}

// ------------------------------------------------------------------  Home
void goHome() {
    currentPan  = homePan;
    currentTilt = homeTilt;
    servoPan.write(currentPan);
    servoTilt.write(currentTilt);
    Serial.println("HOME");
}

// ------------------------------------------------------------------  Alarm
void playAlarm() {
    for (int i = 0; i < 5; i++) {
        tone(PIN_ALARM, 2000, 150);
        delay(200);
        tone(PIN_ALARM, 1500, 150);
        delay(200);
    }
    noTone(PIN_ALARM);
}
