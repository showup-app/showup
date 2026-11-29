# ShowUp — Frontend
<img src="assets/icon.png" alt="ShowUp Logo" width="300">

## Overview
The ShowUp frontend component is a TypeScript mobile app built with React Native and the Expo SDK. It serves as a presentation layer that users interact with, and communicates with the backend API to perform actions such as creating a game, joining a game, and marking attendance. Due to project constraints and limitations, the app is not deployed on mobile app stores and runs locally through an IOS simulator (through XCode on Mac), an Android simulator (through Android Studio), or a physical IOS/Android device with the Expo Go app installed. 

## Setup Instructions
The ShowUp frontend app requires a functional instance of the backend to be running. Refer to the [backend setup instructions](/backend/README.md) for instructions. The app also requires a physical or simulated IOS/Android device compatible with Expo Go 58 to access the app. A physical IOS/Android device with the latest version of the [Expo Go](https://expo.dev/go) app installed can access the app using a QR code. Without a physical device, emulation can be achieved through Android Studio for Android devices and XCode for IOS devices (requires a Mac computer).

The setup instructions are as follows:
1. Ensure that Node.js is installed on the syste, verify using ``node --version``
2. Clone the repository using ``git clone https://github.com/showup-app/showup``
3. Change into the frontend directory using ``cd ./frontend``
4. Install dependencies using ``npm install``
5. Create a ``.env`` file with the following contents: ``EXPO_PUBLIC_API_URL=https://showup-api-d572.onrender.com``.
> Alternatively, update the EXPO_PUBLIC_API_URL value to a local backend instance, if running the backend locally
6. Start the app using ``npx expo start``
7. View the app using the method of your choice, as explained above. Physical devices can scan the app QR code to view in Expo Go, whereas simulated devices must be started directly.

## Application Components
- **Screens**: Screens are the components that users primarily interact with. The screen code (located in ``/src/screens``) defines the presentation, state, and interactions for all the app screens. This includes screens for creating a game, viewing the user's profile, and login/register.
- **Components**: Components are the isolated building blocks of React Native code that contribute to code reuse and maintainability. The component code (located in ``/src/components``) includes several types of components that are used throughout all the screens. This allows UI elements such as buttons, form inputs, and game cards to have a unified structure that contributes to design consistency across the entire app.
- **Navigation**: Navigation handles transitions between screens. The navigation code (located in ``/src/navigation``) defines the specific navigation structure of the app into an auth stack and an app stack. The app stack includes all the screens that an authenticated user can view (such as profile, home, create game, etc) and the auth stack includes screens that unauthenticated users see when opening the app (such as the splash screen, and the login/register screens). The navigation code uses an external package called ``react-navigation/native`` which provides the utilities for defining the navigation structure, and handling state change when navigating between screens.
- **Context**: Context refers to the global state management implemented in the app, which currently only includes saving basic user information and the user's authentication token, allowing state to be shared across all screens. Context implements React's Context API, which provides utilities for complex state management across the entire app. The context code (in ``/src/context``) manages the user's state across the app including login/logout handlers, and secure bearer token storage through the Expo SDK's ``expo-secure-store`` package. This state allows screens across the app to access the currently logged-in user's information, and execute authenticated backend API requests using their bearer token.
- **Services**: Services include the layer of the frontend that executes backend API endpoints. This provides a reusable request handler, which uses the ``fetch()`` API to execute HTTP requests for backend endpoints. This provides a centralized manner for the application to handle API error handling, JSON body parsing, and auth token injection in authenticated API requests. This layer exposes several functions that screens use to call specific API endpoints without any knowledge of the API's implementation.
- **Hooks**: Hooks are specialized functions that manipulate screen state, and contribute to better maintainability and code reuse. The two hooks implemented are ``useAsync`` (which handles loading and error states when screens make API calls) and ``useGameDetailsActions`` (which isolates logic for joining/leaving, cancelling, and removing a player in the game details screen).
- **Theme**: The app theme defines a standard set of colors, spacing, typography, and shared styles used across UI components and screens. This contributes to UI standardization, as components can reuse theme tokens when defining app styles, giving the app uniformity and allowing styles to be easily changed in one place.
- **Types**: Types define shared custom TypeScript types that are used across the app. This includes types for authentication, games API request and response bodies, and custom theme types. These types are reused among screens, allowing for predictable object access across the entire app.
- **Utils**: Contains various small and isolated utility functions used across components for formatting, date parsing, and app business logic. 

## File Structure
```
frontend # Main frontend root directory
├───assets # Styles of different logo images used on IOS & Android
└───src # Source code directory
    ├───components # Reusable React Native UI building blocks
    │   ├───form # Components used in forms
    │   ├───game # Components that display game and player information
    │   ├───layout # Generic app views for loading, error, and screen titles
    │   └───ui # Miscellaneous components, such as buttons, modals, toasts, etc
    ├───context # Global user state management utilities
    ├───hooks # Specialized helpers that manage component data fetching state and game details action handlers
    ├───navigation # Navigation types and utilities for both auth & app stacks
    ├───screens # Main user-facing components, define the presentation and logic of every screen
    ├───services # API request handling logic, and functions used in screens
    ├───theme # Standardized set of colours, typography, spacing, and shared styles used across the app
    ├───types # Custom type definitions for models, request & response bodies, and authentication
    ├───utils # Various helper functions for date formatting, game logic, and sport icons
    └───__tests__ # Unit and functional tests created with Jest
```

## Continuous Integration
The frontend app contains a CI pipeline implemented using GitHub Actions that runs automatically on a pull request or a push to the ``main`` branch. The pipeline contributes to a high standard of code quality and maintainability, ensuring that code entering the main branch complies with a number of quality checks. This allows issues to be identified early, and improves the overall project code quality. 

[The workflow file](/.github/workflows/frontend.yml) defines the following steps:
1. Checkout Repository: The CI runner uses an Ubuntu instance to checkout the repository files
2. Setup Node.js: Installs ``Node.js`` version 24 with npm
3. Install Dependencies: Installs all of the packages depended on by the app
4. Run Linter: Runs ESLint to verify that the project code complies with linting rules, ensuring code quality
5. Run Formatter: Runs Prettier to check if the app's code is formatted properly, ensuring code readability
6. Run TypeScript check: Runs the TypeScript compiler to ensure that the app correctly complies with type safety standards
7. Run Tests: Runs the app's entire test suite, ensuring functional code

## Unit and Functional Tests
The frontend app contains a comprehensive test suite totaling 71 test cases. The tests include functional tests for all the screens and important UI components such as ``GameCard`` and ``PlayerCard``. Unit tests are also included, which test the isolated helper functions. Overall, the tests cover >98% code coverage for all components tested. The tests are built using the Jest framework with the React Native Testing Library, which allows user actions to be simulated. The tests include a set of mocks that abstract various external dependencies, such as the backend API and screen navigation.

## AI Disclosure
Various parts of the frontend app were created with the use of AI-assisted coding tools, and human-reviewed afterwards. See code comments for particular sections of code where AI tools were used.