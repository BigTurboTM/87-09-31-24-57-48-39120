// Every place at the file manager's side opens with a click, all over its row.
// Taps are part of the test of the whole desktop.
#include "look.h"
#include <KFilePlacesModel>
#include <KFilePlacesView>
#include <QtTest>

class PlacesTest : public QObject {
    Q_OBJECT

    KFilePlacesModel m_model;
    KFilePlacesView m_view;

private Q_SLOTS:
    void initTestCase() {
        QCOMPARE(QApplication::style()->metaObject()->className(), "GlassStyle");
        m_view.setModel(&m_model);
        m_view.resize(200, 800);
        m_view.show();
        QVERIFY(QTest::qWaitForWindowExposed(&m_view));
        QTest::qWait(100); // The style's own drawing comes a moment later
        QVERIFY(m_model.rowCount() > 1);

        // The first row is at the top, whatever is hidden above it.
        const QRect first = m_view.visualRect(m_model.index(0, 0));
        QCOMPARE(m_view.viewport()->mapTo(&m_view, first.bottomLeft()).y(), Look::rowHeight + 1);
    }

    void open_data() {
        QTest::addColumn<double>("height");
        for (const double height : {0.15, 0.5, 0.85}) QTest::addRow("%g of the row", height) << height;
    }

    void open() {
        QFETCH(double, height);
        QSignalSpy opened(&m_view, &KFilePlacesView::placeActivated);
        int places = 0;
        for (int row = 0; row < m_model.rowCount(); ++row) {
            const auto index = m_model.index(row, 0);
            if (m_view.isRowHidden(row) || m_model.setupNeeded(index)) continue;
            // A group's first row has room for a heading above what is drawn.
            QRect area = m_view.visualRect(index);
            area.setTop(area.bottom() - Look::rowHeight - 1);
            QVERIFY(m_view.viewport()->mapTo(&m_view, area.topLeft()).y() >= 0);
            const QPoint spot(area.center().x(), area.top() + int(area.height() * height));
            QTest::mouseClick(m_view.viewport(), Qt::LeftButton, {}, spot);
            ++places;
            QTRY_COMPARE_WITH_TIMEOUT(opened.count(), places, 1000);
            QCOMPARE(opened.last().first().toUrl(), KFilePlacesModel::convertedUrl(m_model.url(index)));
        }
        QVERIFY(places > 1);
    }
};

QTEST_MAIN(PlacesTest)
#include "test.moc"
