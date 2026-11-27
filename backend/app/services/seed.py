from datetime import date, datetime, timedelta
from sqlalchemy.orm import Session
from app.core.security import hash_password
from app.models import (
    AuditLog, Category, CourseQuota, EquipmentUnit, Item, Loan,
    Notification, Request, SystemSettings, UniversityRecord, User, utcnow
)


def seed_database(db: Session) -> None:
    """
    Idempotent seed script matching the exact canonical dataset from
    SE_SRS_Deliverable_1_2_3_Final.docx wireframes.
    """
    if db.query(User).count() > 0:
        return

    # 1. System Settings (defaults matching Screen 31 wireframe)
    settings = SystemSettings(
        id=1,
        default_max_loan_days=7,
        pickup_hold_days=2,
        max_active_loans_and_approved=5,
        reminder_before_due_days=1,
        default_low_stock_threshold=10,
        overdue_reminder_interval_days=3,
        allow_profile_photo_upload=True,
    )
    db.add(settings)

    # 2. Users (matching Screens 1, 3, 7, 11, 12, 13, 14, 15, 21, 24, 26)
    pwd_student = hash_password("Student123!")
    pwd_inst = hash_password("Instructor123!")
    pwd_tech = hash_password("Tech123!")
    pwd_admin = hash_password("Admin123!")

    users = [
        User(university_id="22-101234", full_name="Sara Ahmed", email="sara.ahmed@university.edu", password_hash=pwd_student, role="Student", status="Active"),
        User(university_id="22-101120", full_name="A. Hassan", email="a.hassan@university.edu", password_hash=pwd_student, role="Student", status="Active"),
        User(university_id="22-101140", full_name="M. Said", email="m.said@university.edu", password_hash=pwd_student, role="Student", status="Active"),
        User(university_id="22-101155", full_name="L. Omar", email="l.omar@university.edu", password_hash=pwd_student, role="Student", status="Active"),
        User(university_id="22-101188", full_name="S. Adel", email="s.adel@university.edu", password_hash=pwd_student, role="Student", status="Active"),
        User(university_id="22-101199", full_name="N. Youssef", email="n.youssef@university.edu", password_hash=pwd_student, role="Student", status="Inactive"),
        User(university_id="FAC-201", full_name="Dr. Mona", email="mona@university.edu", password_hash=pwd_inst, role="Instructor", status="Active"),
        User(university_id="STF-101", full_name="T. Karim", email="karim@university.edu", password_hash=pwd_tech, role="Technician", status="Active"),
        User(university_id="STF-102", full_name="M. Fathy", email="fathy@university.edu", password_hash=pwd_tech, role="Technician", status="Active"),
        User(university_id="ADM-001", full_name="A. Nabil", email="admin@university.edu", password_hash=pwd_admin, role="Administrator", status="Active"),
    ]
    db.add_all(users)
    db.flush()
    u = {usr.email: usr for usr in users}

    # 3. University Records (read-only roster for Screen 27 Verify ID)
    roster = [
        UniversityRecord(university_id="22-101234", full_name="Sara Ahmed", email="sara.ahmed@university.edu", role="Student"),
        UniversityRecord(university_id="22-101097", full_name="Amr Edris", email="amr.edris@university.edu", role="Student"),
        UniversityRecord(university_id="22-101026", full_name="Mourad ElShorbagy", email="mourad.elshorbagy@university.edu", role="Student"),
        UniversityRecord(university_id="22-101229", full_name="Youssef Rahmo", email="youssef.rahmo@university.edu", role="Student"),
        UniversityRecord(university_id="FAC-205", full_name="Dr. Walaa Medhat", email="walaa.medhat@university.edu", role="Instructor"),
    ]
    db.add_all(roster)

    # 4. Category Hierarchy (matching Screen 28 wireframe)
    cat_elec = Category(name="Electronics", parent_id=None)
    cat_test = Category(name="Test equipment", parent_id=None)
    cat_comp = Category(name="Components (consumables)", parent_id=None)
    db.add_all([cat_elec, cat_test, cat_comp])
    db.flush()

    cat_mcu = Category(name="Microcontrollers", parent_id=cat_elec.id)
    cat_sens = Category(name="Sensors", parent_id=cat_elec.id)
    cat_act = Category(name="Actuators & Prototyping", parent_id=cat_elec.id)
    db.add_all([cat_mcu, cat_sens, cat_act])
    db.flush()

    # 5. Items & Serialized Equipment Units (matching Screens 4, 17, 19, 21)
    arduino = Item(
        name="Arduino Uno R3 Kit", category_id=cat_mcu.id, type="equipment",
        quantity=0, reserved_quantity=1, min_threshold=3, max_loan_days=7,
        description="Includes Arduino Uno R3 board, USB cable, and mini breadboard."
    )
    osc = Item(
        name="Digital Oscilloscope", category_id=cat_test.id, type="equipment",
        quantity=0, reserved_quantity=0, min_threshold=1, max_loan_days=7,
        description="Dual-channel 100 MHz digital storage oscilloscope with probes."
    )
    resistors = Item(
        name="10kΩ Resistors", category_id=cat_comp.id, type="consumable",
        quantity=90, reserved_quantity=0, min_threshold=100, max_loan_days=None,
        description="1/4W 5% carbon film resistors supplied in loose units for lab circuits."
    )
    ultrasonic = Item(
        name="Ultrasonic Sensor", category_id=cat_sens.id, type="equipment",
        quantity=0, reserved_quantity=0, min_threshold=5, max_loan_days=7,
        description="HC-SR04 ultrasonic distance sensor module (2 cm – 400 cm)."
    )
    servo = Item(
        name="Servo Motor", category_id=cat_act.id, type="equipment",
        quantity=0, reserved_quantity=2, min_threshold=3, max_loan_days=7,
        description="SG90 9g micro servo motor with horn kit."
    )
    multimeter = Item(
        name="Multimeter", category_id=cat_test.id, type="equipment",
        quantity=0, reserved_quantity=0, min_threshold=2, max_loan_days=7,
        description="Auto-ranging digital multimeter with test leads."
    )
    breadboard = Item(
        name="Breadboard", category_id=cat_act.id, type="equipment",
        quantity=0, reserved_quantity=0, min_threshold=3, max_loan_days=7,
        description="830 tie-point solderless prototyping breadboard."
    )
    jumpers = Item(
        name="Jumper Wires", category_id=cat_comp.id, type="consumable",
        quantity=12, reserved_quantity=0, min_threshold=20, max_loan_days=None,
        description="Male-to-male 20 cm prototyping jumper wire packs."
    )
    db.add_all([arduino, osc, resistors, ultrasonic, servo, multimeter, breadboard, jumpers])
    db.flush()

    units = []
    # Arduino Uno R3 Kit: 10 units (7 physically Available - 1 reserved = 6 available; 3 Loaned including ARD-0042)
    for i in range(1, 8):
        units.append(EquipmentUnit(item_id=arduino.id, serial_id=f"ARD-000{i}", status="Available"))
    ard_42 = EquipmentUnit(item_id=arduino.id, serial_id="ARD-0042", status="Loaned")
    units.extend([
        ard_42,
        EquipmentUnit(item_id=arduino.id, serial_id="ARD-0043", status="Loaned"),
        EquipmentUnit(item_id=arduino.id, serial_id="ARD-0044", status="Loaned"),
    ])

    # Digital Oscilloscope: 4 units (all 4 Loaned -> 0 / 4)
    osc_04 = EquipmentUnit(item_id=osc.id, serial_id="OSC-0004", status="Loaned")
    units.extend([
        EquipmentUnit(item_id=osc.id, serial_id="OSC-0001", status="Loaned"),
        EquipmentUnit(item_id=osc.id, serial_id="OSC-0002", status="Loaned"),
        EquipmentUnit(item_id=osc.id, serial_id="OSC-0003", status="Loaned"),
        osc_04,
    ])

    # Ultrasonic Sensor: 12 units (2 Available, 10 Loaned -> Low stock since 2 < 5)
    for i in range(1, 3):
        units.append(EquipmentUnit(item_id=ultrasonic.id, serial_id=f"USN-000{i}", status="Available"))
    for i in range(3, 13):
        units.append(EquipmentUnit(item_id=ultrasonic.id, serial_id=f"USN-{i:04d}", status="Loaned"))

    # Servo Motor: 12 units (10 Available including SRV-0009, SRV-0011, SRV-0012; 2 reserved for R-1041)
    srv_09 = EquipmentUnit(item_id=servo.id, serial_id="SRV-0009", status="Available")
    units.append(srv_09)
    for i in range(10, 21):
        units.append(EquipmentUnit(item_id=servo.id, serial_id=f"SRV-{i:04d}", status="Available"))

    # Multimeter: 6 units (4 Available, 1 Loaned MM-0117, 1 Damaged MM-0119)
    mm_117 = EquipmentUnit(item_id=multimeter.id, serial_id="MM-0117", status="Loaned")
    mm_119 = EquipmentUnit(item_id=multimeter.id, serial_id="MM-0119", status="Damaged", condition_notes="Cracked LCD screen on return")
    units.extend([
        EquipmentUnit(item_id=multimeter.id, serial_id="MM-0113", status="Available"),
        EquipmentUnit(item_id=multimeter.id, serial_id="MM-0114", status="Available"),
        EquipmentUnit(item_id=multimeter.id, serial_id="MM-0115", status="Available"),
        EquipmentUnit(item_id=multimeter.id, serial_id="MM-0116", status="Available"),
        mm_117,
        mm_119,
    ])

    # Breadboard: 6 units (5 Available, 1 Loaned BB-0003)
    bb_03 = EquipmentUnit(item_id=breadboard.id, serial_id="BB-0003", status="Loaned")
    for i in range(1, 6):
        units.append(EquipmentUnit(item_id=breadboard.id, serial_id=f"BB-001{i}", status="Available"))
    units.append(bb_03)

    db.add_all(units)
    db.flush()

    today = date.today()
    sara = u["sara.ahmed@university.edu"]
    hassan = u["a.hassan@university.edu"]
    said = u["m.said@university.edu"]
    omar = u["l.omar@university.edu"]
    adel = u["s.adel@university.edu"]
    mona = u["mona@university.edu"]
    karim = u["karim@university.edu"]
    fathy = u["fathy@university.edu"]
    nabil = u["admin@university.edu"]

    # 6. Requests (Pending, Approved, Rejected — matching Screens 9, 11, 12, 13)
    r1041 = Request(
        code="R-1041", student_id=sara.id, item_id=servo.id, request_type="borrow",
        quantity=2, pickup_date=today + timedelta(days=1), return_date=today + timedelta(days=7),
        course_purpose="CSE 211 Robotic Arm Lab", status="Approved",
        decided_by=karim.id, decided_at=utcnow() - timedelta(hours=3),
        hold_expires_at=today + timedelta(days=3), created_at=utcnow() - timedelta(days=2),
    )
    r1045 = Request(
        code="R-1045", student_id=adel.id, item_id=arduino.id, request_type="borrow",
        quantity=1, pickup_date=today + timedelta(days=1), return_date=today + timedelta(days=7),
        course_purpose="Embedded Systems Mini-Project", status="Approved",
        decided_by=karim.id, decided_at=utcnow() - timedelta(hours=2),
        hold_expires_at=today + timedelta(days=3), created_at=utcnow() - timedelta(days=1),
    )
    r1047 = Request(
        code="R-1047", student_id=sara.id, item_id=ultrasonic.id, request_type="borrow",
        quantity=1, pickup_date=today + timedelta(days=2), return_date=today + timedelta(days=8),
        course_purpose="Autonomous Car Obstacle Sensor", status="Pending",
        created_at=utcnow() - timedelta(hours=4),
    )
    r1048 = Request(
        code="R-1048", student_id=hassan.id, item_id=arduino.id, request_type="borrow",
        quantity=1, pickup_date=today + timedelta(days=2), return_date=today + timedelta(days=8),
        course_purpose="CSE 211 Lab 3", status="Pending",
        created_at=utcnow() - timedelta(hours=3),
    )
    r1049 = Request(
        code="R-1049", student_id=said.id, item_id=resistors.id, request_type="issue",
        quantity=20, pickup_date=today + timedelta(days=2), return_date=None,
        course_purpose="EEE 120 Analog Filter Circuit", status="Pending",
        created_at=utcnow() - timedelta(hours=1),
    )
    r1039 = Request(
        code="R-1039", student_id=sara.id, item_id=osc.id, request_type="borrow",
        quantity=1, pickup_date=today - timedelta(days=3), return_date=today + timedelta(days=3),
        course_purpose="Signal Analysis Lab", status="Rejected",
        rejection_reason="Reserved for lab session",
        rejection_message="All 4 oscilloscopes are currently reserved for the senior lab exam.",
        decided_by=karim.id, decided_at=utcnow() - timedelta(days=4),
        created_at=utcnow() - timedelta(days=5),
    )
    db.add_all([r1041, r1045, r1047, r1048, r1049, r1039])

    # 7. Course Quotas (matching Screens 12, 13, 24)
    q201 = CourseQuota(
        code="Q-201", instructor_id=mona.id, course="CSE 211 – Embedded Systems",
        item_id=arduino.id, quantity=5, needed_from=today + timedelta(days=3),
        needed_until=today + timedelta(days=30), status="Approved",
        issued_count=0, returned_count=0, decided_by=karim.id, decided_at=utcnow() - timedelta(hours=5),
    )
    q198 = CourseQuota(
        code="Q-198", instructor_id=mona.id, course="CSE 211 – Embedded Systems",
        item_id=osc.id, quantity=4, needed_from=today - timedelta(days=20),
        needed_until=today - timedelta(days=5), status="Completed",
        issued_count=4, returned_count=4, decided_by=karim.id, decided_at=utcnow() - timedelta(days=21),
    )
    q205 = CourseQuota(
        code="Q-205", instructor_id=mona.id, course="EEE 120 – Robotics Fundamentals",
        item_id=servo.id, quantity=6, needed_from=today + timedelta(days=10),
        needed_until=today + timedelta(days=17), status="Pending",
    )
    q199 = CourseQuota(
        code="Q-199", instructor_id=mona.id, course="EEE 120 – Robotics Fundamentals",
        item_id=breadboard.id, quantity=20, needed_from=today - timedelta(days=10),
        needed_until=today - timedelta(days=3), status="Rejected",
        rejection_reason="Insufficient stock",
        rejection_message="Stockroom currently owns 6 breadboards total.",
        decided_by=karim.id, decided_at=utcnow() - timedelta(days=11),
    )
    db.add_all([q201, q198, q205, q199])

    # 8. Active, Overdue & Historical Loans (matching Screens 7, 8, 11, 14, 15, 19, 20)
    l1042 = Loan(
        code="#1042", borrower_id=sara.id, item_id=arduino.id, unit_id=ard_42.id,
        quantity=1, loan_type="loan", checked_out_by=karim.id,
        checked_out_at=utcnow() - timedelta(days=5), due_date=today + timedelta(days=2),
        status="On loan", checkout_notes="Board, USB cable, and breadboard verified.",
    )
    l1037 = Loan(
        code="#1037", borrower_id=sara.id, item_id=breadboard.id, unit_id=bb_03.id,
        quantity=1, loan_type="loan", checked_out_by=karim.id,
        checked_out_at=utcnow() - timedelta(days=12), due_date=today - timedelta(days=5),
        status="Overdue", checkout_notes="Good condition at check-out.",
    )
    l1043 = Loan(
        code="#1043", borrower_id=sara.id, item_id=osc.id, unit_id=osc_04.id,
        quantity=1, loan_type="loan", checked_out_by=karim.id,
        checked_out_at=utcnow() - timedelta(days=6), due_date=today + timedelta(days=1),
        status="On loan", checkout_notes="Includes two 10x probes.",
    )
    l1038 = Loan(
        code="#1038", borrower_id=omar.id, item_id=multimeter.id, unit_id=mm_117.id,
        quantity=1, loan_type="loan", checked_out_by=karim.id,
        checked_out_at=utcnow() - timedelta(days=15), due_date=today - timedelta(days=8),
        status="Overdue", checkout_notes="Test leads included.",
    )
    l1035 = Loan(
        code="#1035", borrower_id=said.id, item_id=servo.id, unit_id=srv_09.id,
        quantity=1, loan_type="loan", checked_out_by=fathy.id,
        checked_out_at=utcnow() - timedelta(days=20), due_date=today - timedelta(days=13),
        returned_at=utcnow() - timedelta(days=14), returned_by=fathy.id,
        status="Returned", return_condition="Good", inspection_notes="Returned complete and working.",
    )
    l1031 = Loan(
        code="#1031", borrower_id=adel.id, item_id=multimeter.id, unit_id=mm_119.id,
        quantity=1, loan_type="loan", checked_out_by=fathy.id,
        checked_out_at=utcnow() - timedelta(days=10), due_date=today - timedelta(days=3),
        returned_at=utcnow() - timedelta(days=1), returned_by=fathy.id,
        status="Returned late", return_condition="Damaged", inspection_notes="Cracked LCD screen on return.",
    )
    db.add_all([l1042, l1037, l1043, l1038, l1035, l1031])
    db.flush()

    # 9. Notifications (Screens 10 & 25)
    notifs = [
        Notification(
            user_id=sara.id, type="request_approved", title="Request R-1041 approved",
            message="Request R-1041 approved — Servo Motor (×2) can be collected at the stockroom.",
            related_type="request", related_id=r1041.id, is_read=False, email_status="dev_logged",
        ),
        Notification(
            user_id=sara.id, type="due_reminder", title="Item due tomorrow",
            message="Digital Oscilloscope OSC-0004 is due tomorrow. Please return it on time.",
            related_type="loan", related_id=l1043.id, is_read=False, email_status="dev_logged",
        ),
        Notification(
            user_id=sara.id, type="overdue", title="Item overdue",
            message="Breadboard BB-0003 is overdue. Please return it to the stockroom.",
            related_type="loan", related_id=l1037.id, is_read=True, email_status="dev_logged",
        ),
        Notification(
            user_id=sara.id, type="request_rejected", title="Request R-1039 rejected",
            message="Request R-1039 rejected — see the technician's reason in My Requests.",
            related_type="request", related_id=r1039.id, is_read=True, email_status="dev_logged",
        ),
        Notification(
            user_id=mona.id, type="quota_approved", title="Course quota Q-201 approved",
            message="Course quota Q-201 approved — Arduino Uno R3 Kits reserved for CSE 211.",
            related_type="quota", related_id=q201.id, is_read=False, email_status="dev_logged",
        ),
        Notification(
            user_id=mona.id, type="quota_rejected", title="Course quota Q-199 rejected",
            message="Course quota Q-199 rejected — see the technician's reason in My Course Quotas.",
            related_type="quota", related_id=q199.id, is_read=True, email_status="dev_logged",
        ),
    ]
    db.add_all(notifs)

    # 10. Initial Immutable Audit Log entries (Screen 32)
    audits = [
        AuditLog(actor_id=nabil.id, actor_name="A. Nabil", action="Create account", target="22-101234", details="Sara Ahmed (Role: Student)", created_at=utcnow() - timedelta(days=25)),
        AuditLog(actor_id=karim.id, actor_name="T. Karim", action="Check-out", target="Loan #1042", details="Arduino Uno R3 Kit ARD-0042 to Sara Ahmed", created_at=utcnow() - timedelta(days=5)),
        AuditLog(actor_id=fathy.id, actor_name="M. Fathy", action="Return (Damaged)", target="MM-0119", details="Loan #1031 returned damaged by S. Adel", created_at=utcnow() - timedelta(days=1)),
        AuditLog(actor_id=karim.id, actor_name="T. Karim", action="Approve request", target="R-1041", details="Servo Motor × 2 for Sara Ahmed", created_at=utcnow() - timedelta(hours=3)),
    ]
    db.add_all(audits)
    db.commit()
