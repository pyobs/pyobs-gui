# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'rotatorwidget.ui'
##
## Created by: Qt User Interface Compiler version 6.12.1
##
## WARNING! All changes made in this file will be lost when recompiling UI file!
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
    QMetaObject, QObject, QPoint, QRect,
    QSize, QTime, QUrl, Qt)
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QCursor,
    QFont, QFontDatabase, QGradient, QIcon,
    QImage, QKeySequence, QLinearGradient, QPainter,
    QPalette, QPixmap, QRadialGradient, QTransform)
from PySide6.QtWidgets import (QApplication, QFormLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QSizePolicy, QToolButton,
    QVBoxLayout, QWidget)
from . import resources_rc

class Ui_RotatorWidget(object):
    def setupUi(self, RotatorWidget):
        if not RotatorWidget.objectName():
            RotatorWidget.setObjectName(u"RotatorWidget")
        RotatorWidget.resize(250, 130)
        self.verticalLayout = QVBoxLayout(RotatorWidget)
        self.verticalLayout.setSpacing(0)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.verticalLayout.setContentsMargins(0, 0, 0, 0)
        self.groupBox = QGroupBox(RotatorWidget)
        self.groupBox.setObjectName(u"groupBox")
        self.formLayout = QFormLayout(self.groupBox)
        self.formLayout.setObjectName(u"formLayout")
        self.formLayout.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.label_angle = QLabel(self.groupBox)
        self.label_angle.setObjectName(u"label_angle")

        self.formLayout.setWidget(0, QFormLayout.ItemRole.LabelRole, self.label_angle)

        self.horizontalLayout = QHBoxLayout()
        self.horizontalLayout.setSpacing(0)
        self.horizontalLayout.setObjectName(u"horizontalLayout")
        self.labelCurAngle = QLineEdit(self.groupBox)
        self.labelCurAngle.setObjectName(u"labelCurAngle")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.labelCurAngle.sizePolicy().hasHeightForWidth())
        self.labelCurAngle.setSizePolicy(sizePolicy)
        self.labelCurAngle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.labelCurAngle.setReadOnly(True)

        self.horizontalLayout.addWidget(self.labelCurAngle)

        self.butSetAngle = QToolButton(self.groupBox)
        self.butSetAngle.setObjectName(u"butSetAngle")
        icon = QIcon()
        icon.addFile(u":/resources/edit-solid.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        self.butSetAngle.setIcon(icon)

        self.horizontalLayout.addWidget(self.butSetAngle)


        self.formLayout.setLayout(0, QFormLayout.ItemRole.FieldRole, self.horizontalLayout)

        self.label_position = QLabel(self.groupBox)
        self.label_position.setObjectName(u"label_position")

        self.formLayout.setWidget(1, QFormLayout.ItemRole.LabelRole, self.label_position)

        self.labelCurPosition = QLineEdit(self.groupBox)
        self.labelCurPosition.setObjectName(u"labelCurPosition")
        sizePolicy.setHeightForWidth(self.labelCurPosition.sizePolicy().hasHeightForWidth())
        self.labelCurPosition.setSizePolicy(sizePolicy)
        self.labelCurPosition.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.labelCurPosition.setReadOnly(True)

        self.formLayout.setWidget(1, QFormLayout.ItemRole.FieldRole, self.labelCurPosition)

        self.label_status = QLabel(self.groupBox)
        self.label_status.setObjectName(u"label_status")

        self.formLayout.setWidget(2, QFormLayout.ItemRole.LabelRole, self.label_status)

        self.labelCurStatus = QLineEdit(self.groupBox)
        self.labelCurStatus.setObjectName(u"labelCurStatus")
        sizePolicy.setHeightForWidth(self.labelCurStatus.sizePolicy().hasHeightForWidth())
        self.labelCurStatus.setSizePolicy(sizePolicy)
        self.labelCurStatus.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.labelCurStatus.setReadOnly(True)

        self.formLayout.setWidget(2, QFormLayout.ItemRole.FieldRole, self.labelCurStatus)


        self.verticalLayout.addWidget(self.groupBox)

        QWidget.setTabOrder(self.labelCurAngle, self.butSetAngle)
        QWidget.setTabOrder(self.butSetAngle, self.labelCurPosition)
        QWidget.setTabOrder(self.labelCurPosition, self.labelCurStatus)

        self.retranslateUi(RotatorWidget)

        QMetaObject.connectSlotsByName(RotatorWidget)
    # setupUi

    def retranslateUi(self, RotatorWidget):
        RotatorWidget.setWindowTitle(QCoreApplication.translate("RotatorWidget", u"Form", None))
        self.groupBox.setTitle(QCoreApplication.translate("RotatorWidget", u"Rotator", None))
        self.label_angle.setText(QCoreApplication.translate("RotatorWidget", u"Angle:", None))
        self.butSetAngle.setText(QCoreApplication.translate("RotatorWidget", u"set...", None))
        self.label_position.setText(QCoreApplication.translate("RotatorWidget", u"Mechanical:", None))
        self.label_status.setText(QCoreApplication.translate("RotatorWidget", u"Status:", None))
    # retranslateUi

