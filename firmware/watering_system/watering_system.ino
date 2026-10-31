/**
 * Automatic Plant Watering System
 * * Features:
 * - Hysteresis-based pump control
 * - Interrupt Service Routine (ISR) for sensor polling
 * - LCD Status Display
 * * Hardware: Arduino Uno, Soil Moisture Sensor, Relay, 16x2 LCD
 */

#include <LiquidCrystal.h>

// --- Pin Definitions ---
const int SENSOR_PIN = A0;
const int RELAY_PIN = 7;
// LCD Pins: RS, E, D4, D5, D6, D7
const int rs = 12, en = 11, d4 = 5, d5 = 4, d6 = 3, d7 = 2;
LiquidCrystal lcd(rs, en, d4, d5, d6, d7);

// --- Calibration Constants (Adjust based on your sensor) ---
// Readings: Air (Dry) ~600-1023, Water (Wet) ~200-400
const int DRY_VAL = 800; 
const int WET_VAL = 300;

// --- Hysteresis Thresholds (Percentages) ---
const int MOISTURE_LOW_THRESHOLD = 30;  // Pump turns ON below this
const int MOISTURE_HIGH_THRESHOLD = 75; // Pump turns OFF above this

// --- Global Variables ---
volatile bool readSensorFlag = false; // Volatile for ISR access
bool isPumpOn = false;
int currentMoisturePercent = 0;

void setup() {
  // 1. Hardware Initialization
  pinMode(RELAY_PIN, OUTPUT);
  digitalWrite(RELAY_PIN, LOW); // Keep pump off initially
  pinMode(SENSOR_PIN, INPUT);
  
  // 2. LCD Initialization
  lcd.begin(16, 2);
  lcd.print("System Init...");
  delay(1000);
  lcd.clear();
  
  // 3. Timer1 Interrupt Setup (Triggers every ~2 seconds)
  // This replaces standard delay() loops for polling
  noInterrupts();           // Disable interrupts
  TCCR1A = 0;               // Set entire TCCR1A register to 0
  TCCR1B = 0;               // Same for TCCR1B
  TCNT1  = 0;               // Initialize counter value to 0
  
  // Set compare match register for 0.5Hz increments (2 seconds)
  // Formula: (16*10^6) / (1024 * 0.5) - 1 = 31249
  OCR1A = 31249;            
  
  TCCR1B |= (1 << WGM12);   // Turn on CTC mode
  TCCR1B |= (1 << CS12) | (1 << CS10);  // Set CS10 and CS12 bits for 1024 prescaler
  TIMSK1 |= (1 << OCIE1A);  // Enable timer compare interrupt
  interrupts();             // Enable interrupts
}

/**
 * ISR (Interrupt Service Routine) for Timer1
 * Sets a flag to tell the main loop to read sensors.
 * Keeps the ISR short and fast.
 */
ISR(TIMER1_COMPA_vect) {
  readSensorFlag = true;
}

void loop() {
  // Check if Timer ISR triggered a read event
  if (readSensorFlag) {
    readSensorFlag = false; // Reset flag
    
    processSensors();
    updateActuators();
    updateDisplay();
  }
}

void processSensors() {
  int rawValue = analogRead(SENSOR_PIN);
  
  // Constrain reading to calibration limits
  rawValue = constrain(rawValue, WET_VAL, DRY_VAL);
  
  // Map raw value to percentage (0% = Dry, 100% = Wet)
  // Note: map is inverted because high resistance = dry
  currentMoisturePercent = map(rawValue, DRY_VAL, WET_VAL, 0, 100);
}

void updateActuators() {
  // --- Hysteresis Logic ---
  // Only change state if we cross the specific thresholds.
  // This prevents the pump from flickering on/off if moisture is fluctuating at 30%.
  
  if (currentMoisturePercent < MOISTURE_LOW_THRESHOLD) {
    // Soil is too dry -> Turn Pump ON
    digitalWrite(RELAY_PIN, HIGH);
    isPumpOn = true;
  } 
  else if (currentMoisturePercent > MOISTURE_HIGH_THRESHOLD) {
    // Soil is wet enough -> Turn Pump OFF
    digitalWrite(RELAY_PIN, LOW);
    isPumpOn = false;
  }
  // If between 30% and 75%, do nothing (maintain current state)
}

void updateDisplay() {
  lcd.setCursor(0, 0);
  lcd.print("Moisture: ");
  lcd.print(currentMoisturePercent);
  lcd.print("%   "); // Trailing spaces to clear old digits

  lcd.setCursor(0, 1);
  lcd.print("Pump: ");
  if (isPumpOn) {
    lcd.print("ON [Pumping]");
  } else {
    lcd.print("OFF [Idle]  ");
  }
}