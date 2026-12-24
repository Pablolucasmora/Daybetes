# DayBetes_food/routes/__init__.py
"""
Routes package for DayBetes application.

This package contains all route setup functions for different modules:
- assistant_routes: Assistant for logging meals (only when configured)
- auth_routes: Authentication and authorization
- food_routes: Food catalog and management
- fridge_routes: Fridge tab of Food (containers in the fridge and the freezer)
- insulin_routes: Insulin pens and brands
- cart_routes: Shopping cart operations
- main_routes: Main navigation routes
- history_routes: History of eaten meals, day by day
- meal_guess_routes: Probable meals of a day without logged meals, to confirm
- settings_routes: User settings
- study_log_routes: Study logs (glucometer, check-in, context, periods…)
- shortcut_routes: The iPhone shortcut that logs a rescue, a gel or a drink (token, no session)
- undo_routes: Undo the last change that can be undone, and its middleware
- welcome_routes: The welcome of a new account
"""

from .assistant_routes import setup_assistant_routes
from .auth_routes import setup_auth_routes
from .cart_routes import setup_cart_routes
from .food import setup_food_routes
from .fridge_routes import setup_fridge_routes
from .insulin_routes import setup_insulin_routes
from .main_routes import setup_main_routes
from .history_routes import setup_history_routes
from .settings_routes import setup_settings_routes
from .shortcut_routes import setup_shortcut_routes
from .glucose_routes import setup_glucose_routes
from .fitness_routes import setup_fitness_routes
from .meal_guess_routes import setup_meal_guess_routes
from .study_log_routes import setup_study_log_routes
from .undo_routes import setup_undo_routes
from .welcome_routes import setup_welcome_routes

__all__ = [
    'setup_welcome_routes',
    'setup_glucose_routes',
    'setup_fitness_routes',
    'setup_meal_guess_routes',
    'setup_study_log_routes',
    'setup_shortcut_routes',
    'setup_assistant_routes',
    'setup_auth_routes',
    'setup_cart_routes', 
    'setup_food_routes',
    'setup_history_routes',
    'setup_fridge_routes',
    'setup_insulin_routes',
    'setup_main_routes',
    'setup_settings_routes',
    'setup_undo_routes',
]