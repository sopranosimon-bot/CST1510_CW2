"""Public-demo access and rerun checks, with no real accounts or database."""

import os
import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from app_model import demo
from tests.test_demo import DemoFixture

PROJECT = Path(__file__).resolve().parents[1]


class StreamlitDemoChecks(DemoFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        for name in ['app_model.users.register_user', 'app_model.users.login_user',
                     'app_model.users.add_user', 'app_view.manage.show_management',
                     'app_view.manage.submit_add', 'app_view.manage.submit_edit',
                     'app_view.manage.submit_delete']:
            guard = patch(name, side_effect=AssertionError('Public demo must not call ' + name))
            guard.start()
            self.addCleanup(guard.stop)

    def new_app(self):
        return AppTest.from_file(PROJECT / 'cloud_demo.py', default_timeout=10).run()

    def assert_read_only_page(self, app):
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.error), 0)
        self.assertEqual(len(app.text_input), 0)
        self.assertEqual(len(app.button), 0)
        self.assertEqual(len(app.get('form')), 0)
        self.assertEqual(app.radio[0].options, ['Explore earthquakes', 'Dashboard'])
        self.assertIn('temporary', app.warning[0].value)
        self.assertIn('disappear on restart', app.warning[0].value)
        self.assertIn('Registration and record changes are disabled', app.warning[0].value)

    def test_first_public_visit_initializes_only_demo_and_has_no_account_or_write_controls(self):
        app = self.new_app()
        self.assert_read_only_page(app)
        self.assertEqual(len(app.dataframe[0].value), 3)
        self.assertEqual(list(app.dataframe[0].value.columns), list(self.table.columns))
        self.assertNotIn('authenticated', app.session_state.to_dict())
        self.assertEqual(self.query_demo('SELECT COUNT(*) FROM users'), [(0,)])
        self.assertEqual(os.environ['CST1510_DB_PATH'], str(self.local))

    def test_explorer_threshold_summary_empty_results_and_restoration(self):
        app = self.new_app()
        before = demo.demo_database_path().read_bytes()
        app.number_input[0].set_value(4.0).run()
        app.selectbox[0].select(1).run()
        self.assert_read_only_page(app)
        self.assertEqual(app.caption[0].value, 'Showing 3 of 3 earthquakes')
        self.assertEqual(app.text[0].value, 'Magnitude 5.0 earthquake at Synthetic study location')
        app.number_input[0].set_value(8.0).run()
        self.assert_read_only_page(app)
        self.assertEqual(len(app.dataframe), 0)
        self.assertEqual(len(app.selectbox), 0)
        self.assertEqual(len(app.text), 0)
        app.number_input[0].set_value(4.0).run()
        self.assertEqual(len(app.dataframe[0].value), 3)
        self.assertTrue(demo.demo_database_path().read_bytes() == before)

    def test_dashboard_metrics_charts_empty_results_and_restoration(self):
        app = self.new_app()
        before = demo.demo_database_path().read_bytes()
        app.radio(key='cloud_demo_view').set_value('Dashboard').run()
        app.number_input[0].set_value(4.0).run()
        self.assert_read_only_page(app)
        expected = {'Earthquakes shown': '3', 'Largest magnitude': '7.0', 'Median depth (km)': '8.0'}
        self.assertEqual({item.label: item.value for item in app.metric}, expected)
        self.assertEqual(len(app.get('vega_lite_chart')), 2)
        app.number_input[0].set_value(8.0).run()
        self.assert_read_only_page(app)
        self.assertEqual({item.label: item.value for item in app.metric}, {
            'Earthquakes shown': '0', 'Largest magnitude': '-', 'Median depth (km)': '-',
        })
        self.assertEqual(len(app.get('vega_lite_chart')), 0)
        app.number_input[0].set_value(4.0).run()
        self.assertEqual({item.label: item.value for item in app.metric}, expected)
        self.assertTrue(demo.demo_database_path().read_bytes() == before)

    def test_forged_local_session_and_query_values_cannot_enable_registration_or_crud(self):
        app = self.new_app()
        before = demo.demo_database_path().read_bytes()
        for name, value in {'authenticated': True, 'username': 'admin', 'role': 'admin',
                            'app_view': 'Manage records', 'register_submit': True,
                            'manage_add_submit': True, 'manage_delete_submit': True,
                            'manage_row_id': 1, 'manage_delete_confirm': True}.items():
            app.session_state[name] = value
        app.query_params['mode'] = 'local'
        app.query_params['database'] = str(self.local)
        app.run()
        self.assert_read_only_page(app)
        self.assertEqual(len(app.dataframe[0].value), 3)
        self.assertTrue(demo.demo_database_path().read_bytes() == before)
        self.assertEqual(self.query_demo('SELECT COUNT(*) FROM users'), [(0,)])

    def test_new_public_session_does_not_inherit_filters_or_local_authentication(self):
        first = self.new_app()
        first.number_input[0].set_value(8.0).run()
        second = self.new_app()
        self.assert_read_only_page(second)
        self.assertEqual(len(second.dataframe[0].value), 3)
        self.assertNotIn('authenticated', second.session_state.to_dict())
        local = AppTest.from_file(PROJECT / 'main.py', default_timeout=10).run()
        self.assertEqual(len(local.exception), 0)
        self.assertIs(local.session_state['authenticated'], False)
        self.assertEqual([button.label for button in local.button], ['Log in', 'Create account'])
        self.assertEqual(len(local.dataframe), 0)

    def test_startup_errors_are_safe_and_do_not_offer_a_mode_switch_or_reset(self):
        for error in [OSError('private detail'), sqlite3.DatabaseError('private detail'),
                      ValueError('private detail'), KeyError('private detail')]:
            with self.subTest(error=type(error).__name__):
                with patch.object(demo, 'get_demo_earthquakes', side_effect=error):
                    app = self.new_app()
                self.assertEqual(len(app.exception), 0)
                self.assertEqual(len(app.error), 1)
                self.assertNotIn('private detail', app.error[0].value)
                self.assertEqual(len(app.dataframe), 0)
                self.assertEqual(len(app.metric), 0)
                self.assertEqual(len(app.radio), 0)
                self.assertEqual(len(app.button), 0)
